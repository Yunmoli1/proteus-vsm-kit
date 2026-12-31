# -*- coding: utf-8 -*-
"""
Proteus 真实编译网表 (.SDF) 诊断器 + 动态仿真证据检查 + 三层交叉校验总入口

严格遵循 4 条工具可信性铁律：
  1. 三态输出 (PASS / UNVERIFIED / FAIL)：绝不把缺失/过期/无法核对归属的 SDF 报成 PASS；
  2. 防脏缓存机制：对自动发现或指定的 SDF 强制校验新鲜度 (mtime >= .pdsprj) 与器件集合一致性；
  3. 三层独立交叉校验 (`verify`)：static_pdsprj + static_asm + netlist_sdf + dynamic_sim；
  4. 结构化证据输出：支持 --json 输出引脚连通成员、哈希与帧差证据、checked_rules 与 skipped_rules。

命令行用法：
  python sim_inspector.py sdf [path/to/file.SDF] [--project path/to/proj.pdsprj] [--json] [--strict]
  python sim_inspector.py verify <proj.pdsprj> [--asm fw.asm] [--sdf net.SDF | --auto-sdf] [--dynamic dyn.json] [--frames-dir dir] [--json] [--strict]
  python sim_inspector.py run-f12 [等待毫秒] [--project path/to/proj.pdsprj] [--asm fw.asm] [--json]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from proteus_vsm_kit.config import GUI_AUTOMATION_DIR, ensure_mcp_on_path
from proteus_vsm_kit.verification import (
    Finding,
    LayerReport,
    Severity,
    SkippedRule,
    VerificationReport,
    VerificationStatus,
    build_provenance,
    format_report_text,
    make_unverified_layer,
)
from proteus_vsm_kit.vsm_advisor import get_quirks, lint_asm_report, lint_pdsprj_report

SDF_PIN_TYPES = frozenset({"IO", "IP", "OP", "TS", "PS", "PP", "PU", "NC", "OC", "OE"})
SDF_INTERNAL_PART_PREFIXES: tuple[str, ...] = ("#", "_")
BEHAVIORAL_DYNAMIC_RULES: frozenset[str] = frozenset({
    "dynamic-assertions",
    "dynamic-frame-delta",
    "dynamic-waveform-csv",
})

SDF_CORE_RULES: tuple[str, ...] = (
    "sdf-exists-and-readable",
    "sdf-unconnected-bus-pin",
    "sdf-bus-continuity",
    "sdf-8086-no-hex",
    "sdf-8086-dbg-mem",
    "sdf-8086-load-seg",
    "sdf-avr-clkdiv8-active",
    "sdf-stm32-no-raw-bin",
)

# 8086 DIP-40: pin 16..9 -> AD0..AD7; 8259 DIP-28: pin 11..4 -> D0..D7
BUS_PIN_MAPS: dict[str, dict[str, str]] = {
    "8086": {str(16 - i): f"AD{i}" for i in range(8)},
    "8259": {str(11 - i): f"D{i}" for i in range(8)},
    "8259A": {str(11 - i): f"D{i}" for i in range(8)},
}


def find_latest_sdf(*, min_mtime: float | None = None) -> Path | None:
    """在 %TEMP% 中查找最新的 LISA*.SDF（可选过滤必须晚于 min_mtime）。"""
    tmp = Path(os.environ.get("TEMP", tempfile.gettempdir()))
    if not tmp.exists():
        return None
    cands = sorted(tmp.glob("LISA*.SDF"), key=lambda p: p.stat().st_mtime, reverse=True)
    if min_mtime is not None:
        cands = [p for p in cands if p.stat().st_mtime >= min_mtime]
    return cands[0] if cands else None


def parse_sdf(sdf_path: Path) -> tuple[dict[str, dict[str, Any]], dict[str, list[tuple[str, str, str]]]]:
    """解析 ISIS SCHEMATIC DESCRIPTION FORMAT 8.0 (.SDF / .TXT) 真实编译网表。"""
    text = Path(sdf_path).read_text(encoding="latin-1", errors="ignore")
    parts: dict[str, dict[str, Any]] = {}
    nets: dict[str, list[tuple[str, str, str]]] = {}

    section: str | None = None
    cur_net: str | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("*PARTLIST"):
            section = "PARTS"
            continue
        if line.startswith("*NETLIST"):
            section = "NETS"
            cur_net = None
            continue
        if line.startswith("*"):
            section = None
            continue

        if section == "PARTS":
            cols = [c.strip() for c in line.split(",")]
            if len(cols) >= 3:
                ref, dev, val = cols[0], cols[1], cols[2]
                props: dict[str, str] = {}
                for kv in cols[3:]:
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        props[k.strip()] = v.strip()
                parts[ref] = {"device": dev, "value": val, "props": props}

        elif section == "NETS":
            cols = [c.strip() for c in line.split(",")]
            is_member_row = cur_net is not None and len(cols) >= 3 and cols[1].upper() in SDF_PIN_TYPES
            m = re.match(r"^([^,\s]+),(\d+)(?:,.*)?$", line)
            if m and not is_member_row:
                cur_net = m.group(1)
                nets[cur_net] = []
                continue
            if cur_net is not None and len(cols) >= 3:
                nets[cur_net].append((cols[0], cols[1], cols[2]))

    return parts, nets


def inspect_sdf_report(
    sdf_path: Path | None,
    *,
    project_path: Path | None = None,
    auto_discovered: bool = False,
) -> LayerReport:
    """三态诊断 Proteus 真实编译网表 .SDF，支持新鲜度与目标工程一致性交叉校验。"""
    report = LayerReport(layer="netlist_sdf", status=VerificationStatus.UNVERIFIED.value)

    if sdf_path is None:
        return make_unverified_layer(
            "netlist_sdf",
            "sdf-exists-and-readable",
            "No SDF netlist found or supplied; real Proteus netlist connectivity is UNVERIFIED.",
            evidence={"auto_discovered": auto_discovered},
        )

    sdf_path = Path(sdf_path).resolve()
    if not sdf_path.exists():
        report.findings.append(Finding(
            rule_id="sdf-exists-and-readable",
            severity=Severity.ERROR.value,
            target=str(sdf_path),
            message=f"指定的 SDF 网表文件不存在: {sdf_path}",
            evidence={"sdf_path": str(sdf_path), "exists": False},
        ))
        for r in SDF_CORE_RULES[1:]:
            report.skipped_rules.append(SkippedRule(rule_id=r, reason="SDF file does not exist"))
        report.recompute_status()
        return report

    parts, nets = parse_sdf(sdf_path)
    if not parts and not nets:
        report.findings.append(Finding(
            rule_id="sdf-exists-and-readable",
            severity=Severity.ERROR.value,
            target=sdf_path.name,
            message=f"SDF 网表 {sdf_path.name} 缺少有效的 *PARTLIST 与 *NETLIST 区段，疑似文件损坏或为空。",
            evidence={"sdf_path": str(sdf_path), "size_bytes": sdf_path.stat().st_size},
        ))
        for r in SDF_CORE_RULES[1:]:
            report.skipped_rules.append(SkippedRule(rule_id=r, reason="Parsed empty SDF without *PARTLIST/*NETLIST"))
        report.recompute_status()
        return report

    report.checked_rules.append("sdf-exists-and-readable")

    # 1. 新鲜度与工程一致性校验（防 %TEMP%\LISA*.SDF 读到旧缓存或别的工程！）
    sdf_mtime = sdf_path.stat().st_mtime
    project_match_ev: dict[str, Any] = {"checked": False}
    if project_path is not None:
        project_path = Path(project_path).resolve()
        if project_path.exists():
            proj_mtime = project_path.stat().st_mtime
            if sdf_mtime + 0.5 < proj_mtime:
                report.skipped_rules.append(SkippedRule(
                    rule_id="sdf-freshness",
                    reason=(
                        f"SDF ({sdf_path.name}) is older than target .pdsprj ({project_path.name}); "
                        f"recompile/re-run simulation in Proteus to emit a fresh SDF."
                    ),
                    evidence={
                        "sdf_mtime": sdf_mtime,
                        "pdsprj_mtime": proj_mtime,
                        "lag_seconds": round(proj_mtime - sdf_mtime, 2),
                    },
                ))
                report.findings.append(Finding(
                    rule_id="sdf-freshness",
                    severity=Severity.WARNING.value,
                    target=sdf_path.name,
                    message=f"网表 {sdf_path.name} 的修改时间早于工程 {project_path.name}（旧 {proj_mtime - sdf_mtime:.1f}s），可能是过期缓存，不能据此认证最新原理图 PASS。",
                    evidence={"sdf_mtime": sdf_mtime, "pdsprj_mtime": proj_mtime},
                ))
            else:
                report.checked_rules.append("sdf-freshness")

            # 对比 .pdsprj 器件清单与 SDF *PARTLIST
            try:
                ensure_mcp_on_path()
                from proteus_mcp.engine.proteus_project import Project

                proj = Project(str(project_path))
                proj_refs = {c["ref"] for c in proj.components()}
                sdf_refs = set(parts.keys())
                missing_in_sdf = sorted(proj_refs - sdf_refs)
                raw_extra = sorted(sdf_refs - proj_refs)
                ignored_internal_extra = [r for r in raw_extra if r.startswith(SDF_INTERNAL_PART_PREFIXES)]
                extra_in_sdf = [r for r in raw_extra if not r.startswith(SDF_INTERNAL_PART_PREFIXES)]
                project_match_ev = {
                    "checked": True,
                    "project_ref_count": len(proj_refs),
                    "sdf_ref_count": len(sdf_refs),
                    "missing_in_sdf": missing_in_sdf,
                    "extra_in_sdf": extra_in_sdf,
                    "ignored_internal_extra": ignored_internal_extra,
                }
                report.checked_rules.append("sdf-project-match")
                if missing_in_sdf or extra_in_sdf:
                    detail_parts: list[str] = []
                    if missing_in_sdf:
                        detail_parts.append(f"缺失 {len(missing_in_sdf)} 个工程器件: {', '.join(missing_in_sdf[:10])}")
                    if extra_in_sdf:
                        detail_parts.append(f"多出 {len(extra_in_sdf)} 个非本工程器件: {', '.join(extra_in_sdf[:10])}")
                    report.findings.append(Finding(
                        rule_id="sdf-project-match",
                        severity=Severity.ERROR.value,
                        target=sdf_path.name,
                        message=(
                            f"SDF 网表与目标工程 {project_path.name} 器件表不一致（{'；'.join(detail_parts)}），"
                            f"疑似读到了其他工程的残留或错配 SDF！"
                        ),
                        evidence=project_match_ev,
                    ))
            except Exception as exc:
                report.skipped_rules.append(SkippedRule(
                    rule_id="sdf-project-match",
                    reason=f"Could not parse target .pdsprj to cross-check *PARTLIST: {type(exc).__name__}: {exc}",
                ))
        else:
            report.skipped_rules.append(SkippedRule(
                rule_id="sdf-freshness",
                reason=f"Reference project path does not exist: {project_path}",
            ))
            report.skipped_rules.append(SkippedRule(
                rule_id="sdf-project-match",
                reason=f"Reference project path does not exist: {project_path}",
            ))
    elif auto_discovered:
        # 自动从 %TEMP% 抓取但未指定 --project 时，无法证明它属于哪个工程 -> 铁律 1 严禁误报 PASS
        report.skipped_rules.append(SkippedRule(
            rule_id="sdf-project-match",
            reason="Auto-discovered %TEMP%\\LISA*.SDF without --project cannot prove ownership/freshness; pass --project <file.pdsprj>.",
            evidence={"sdf_path": str(sdf_path)},
        ))

    # 2. 建立 (ref, pin) -> (net_name, members) 反向索引
    pin_index: dict[tuple[str, str], tuple[str, list[tuple[str, str, str]]]] = {}
    for net_name, members in nets.items():
        for ref, _ptype, pin in members:
            pin_index[(ref, pin)] = (net_name, members)

    # 3. 检查 8086 / 8259 总线物理引脚是否孤立（独立于网络命名，按物理脚号精确取证）
    report.checked_rules.append("sdf-unconnected-bus-pin")
    report.checked_rules.append("sdf-bus-continuity")
    bus_connectivity_ev: dict[str, list[dict[str, Any]]] = {}

    for ref, info in parts.items():
        dev_upper = info["device"].upper()
        pin_map = BUS_PIN_MAPS.get(dev_upper)
        if not pin_map:
            continue
        entries: list[dict[str, Any]] = []
        for phys_pin, sig_name in pin_map.items():
            rec = pin_index.get((ref, phys_pin))
            if rec is None:
                entry = {"pin": phys_pin, "signal": sig_name, "net": None, "member_count": 0, "members": []}
                entries.append(entry)
                report.findings.append(Finding(
                    rule_id="sdf-unconnected-bus-pin",
                    severity=Severity.ERROR.value,
                    target=f"{ref}.{sig_name}(pin {phys_pin})",
                    message=f"{ref} ({info['device']}) 引脚 {phys_pin} ({sig_name}) 在 *NETLIST 中完全缺失，总线断路！",
                    evidence={"ref": ref, "device": info["device"], **entry},
                ))
            else:
                net_name, members = rec
                member_strs = [f"{r}.{p}" for r, _, p in members]
                entry = {
                    "pin": phys_pin,
                    "signal": sig_name,
                    "net": net_name,
                    "member_count": len(members),
                    "members": member_strs,
                }
                entries.append(entry)
                if len(members) <= 1:
                    report.findings.append(Finding(
                        rule_id="sdf-unconnected-bus-pin",
                        severity=Severity.ERROR.value,
                        target=f"{ref}.{sig_name}(pin {phys_pin})",
                        message=f"{ref} ({info['device']}) 引脚 {phys_pin} ({sig_name}) 未接入总线，孤立在 {net_name}！",
                        evidence={"ref": ref, "device": info["device"], **entry},
                    ))
        bus_connectivity_ev[ref] = entries

    # 4. 检查 8086 / AVR / STM32 真实编译网表中的关键属性
    report.checked_rules.extend([
        "sdf-8086-no-hex",
        "sdf-8086-dbg-mem",
        "sdf-8086-load-seg",
        "sdf-avr-clkdiv8-active",
        "sdf-stm32-no-raw-bin",
    ])
    has_8259 = any("8259" in info["device"].upper() for info in parts.values())
    for ref, info in parts.items():
        dev_u = info["device"].upper()
        pr = info["props"]
        if dev_u == "8086":
            prog = pr.get("PROGRAM", "")
            if prog.lower().endswith(".hex"):
                report.findings.append(Finding(
                    rule_id="sdf-8086-no-hex",
                    severity=Severity.ERROR.value,
                    target=ref,
                    message=f"{ref} PROGRAM={prog}（.hex 不被 Proteus 8086 支持，请改 .com/.bin/.exe）",
                    evidence={"ref": ref, "PROGRAM": prog},
                ))
            mem_raw = pr.get("DBG_MEM_SIZE", "0")
            try:
                mem_val = int(mem_raw, 0)
            except ValueError:
                mem_val = 0
            if mem_val < 0x1000:
                report.findings.append(Finding(
                    rule_id="sdf-8086-dbg-mem",
                    severity=Severity.ERROR.value,
                    target=ref,
                    message=f"{ref} DBG_MEM_SIZE={mem_raw}（必须设为 0x10000）",
                    evidence={"ref": ref, "DBG_MEM_SIZE": mem_raw, "parsed_int": mem_val},
                ))
            load_raw = pr.get("LOAD_SEG", "0")
            try:
                load_val = int(load_raw, 0)
            except ValueError:
                load_val = 0
            if has_8259 and load_val == 0:
                report.findings.append(Finding(
                    rule_id="sdf-8086-load-seg",
                    severity=Severity.ERROR.value,
                    target=ref,
                    message=f"{ref} LOAD_SEG={load_raw} 在存在 8259 时会覆盖中断向量表，请设为 0x0800。",
                    evidence={"ref": ref, "LOAD_SEG": load_raw, "has_8259": True},
                ))
        elif dev_u.startswith(("ATMEGA", "ATTINY", "AT90")) or "AVR2" in pr.get("MODDLL", "").upper():
            if str(pr.get("CLKDIV8", "")).strip() == "0":
                report.findings.append(Finding(
                    rule_id="sdf-avr-clkdiv8-active",
                    severity=Severity.WARNING.value,
                    target=ref,
                    message=f"{ref} ({info['device']}) CLKDIV8=0（AVR 8 分频开启），实际主频除以 8 易致延时与串口异常。",
                    evidence={"ref": ref, "device": info["device"], "CLKDIV8": "0"},
                ))
        elif dev_u.startswith("STM32") or pr.get("ITFMOD", "").upper() == "CM3STM":
            prog = pr.get("PROGRAM", "")
            if prog.lower().endswith(".bin"):
                report.findings.append(Finding(
                    rule_id="sdf-stm32-no-raw-bin",
                    severity=Severity.ERROR.value,
                    target=ref,
                    message=f"{ref} ({info['device']}) PROGRAM={prog}（裸 .bin 无 Flash 基址），请改用 .elf / .axf / .hex。",
                    evidence={"ref": ref, "device": info["device"], "PROGRAM": prog},
                ))

    # 5. 收集关键控制信号网络证据（大小写无关匹配）
    nets_upper = {k.upper(): [f"{r}.{p}" for r, _, p in v] for k, v in nets.items()}
    control_nets = {
        sig: nets_upper[sig]
        for sig in ("RESET", "ALE", "RD", "WR", "MIO", "CS55", "CS53", "CS59", "INTR", "INTA", "IRQ0")
        if sig in nets_upper
    }
    ad_nets = {f"AD{i}": nets_upper.get(f"AD{i}", []) for i in range(8)}

    report.evidence = {
        "sdf_path": str(sdf_path),
        "auto_discovered": auto_discovered,
        "part_count": len(parts),
        "net_count": len(nets),
        "project_match": project_match_ev,
        "bus_pin_connectivity": bus_connectivity_ev,
        "ad_bus_nets": ad_nets,
        "control_nets": control_nets,
    }
    report.recompute_status()
    if report.status == VerificationStatus.PASS.value:
        report.summary = f"Compiled SDF netlist ({len(parts)} parts, {len(nets)} nets) passed all {len(report.checked_rules)} rules."
    elif report.status == VerificationStatus.FAIL.value:
        report.summary = f"Compiled SDF netlist failed with {report.error_count} ERROR(s)."
    else:
        report.summary = f"Compiled SDF netlist is UNVERIFIED ({len(report.skipped_rules)} skipped/caveat rule(s))."
    return report


SIM_LOG_ERROR_RE = re.compile(
    r"(?i)\b(?:fatal|error|cannot open|failed to load|no model specified|unknown opcode|"
    r"simulation failed|stack overflow|access violation|invalid program|file not found)\b"
)
SIM_LOG_WARN_RE = re.compile(
    r"(?i)(?:\b(?:warning|not running in real time|excessive cpu load|contention)\b|"
    r"received data whilst busy)"
)


def inspect_dynamic_report(
    *,
    dynamic_json: Path | None = None,
    frames_dir: Path | None = None,
    sim_log: Path | None = None,
    waveform_csv: Path | None = None,
    min_transitions: int = 1,
) -> LayerReport:
    """Layer 3 动态仿真行为校验（支持断言 JSON / 帧差分目录 / Proteus 仿真日志 / 波形 CSV）。"""
    if dynamic_json is None and frames_dir is None and sim_log is None and waveform_csv is None:
        return make_unverified_layer(
            "dynamic_sim",
            "dynamic-simulation-verification",
            "No dynamic simulation assertions JSON, frame sequence, simulation log, or waveform CSV was supplied.",
        )

    report = LayerReport(layer="dynamic_sim", status=VerificationStatus.UNVERIFIED.value)
    evidence: dict[str, Any] = {}

    if dynamic_json is not None:
        dj = Path(dynamic_json).resolve()
        if not dj.exists():
            report.findings.append(Finding(
                rule_id="dynamic-assertions-readable",
                severity=Severity.ERROR.value,
                target=str(dj),
                message=f"动态断言文件不存在: {dj}",
                evidence={"path": str(dj)},
            ))
        else:
            try:
                data = json.loads(dj.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("JSON root must be an object")
            except Exception as exc:
                report.findings.append(Finding(
                    rule_id="dynamic-assertions-readable",
                    severity=Severity.ERROR.value,
                    target=dj.name,
                    message=f"动态断言 JSON 格式损坏: {exc}",
                    evidence={"path": str(dj), "error": f"{type(exc).__name__}: {exc}"},
                ))
            else:
                assertions = data.get("assertions", [])
                if not isinstance(assertions, list) or not assertions:
                    report.skipped_rules.append(SkippedRule(
                        rule_id="dynamic-assertions",
                        reason="Dynamic assertions JSON contains 0 assertions; cannot certify PASS.",
                        evidence={"path": str(dj)},
                    ))
                else:
                    report.checked_rules.append("dynamic-assertions")
                    passed_cnt = 0
                    for item in assertions:
                        name = str(item.get("name", "unnamed"))
                        ok = bool(item.get("passed"))
                        if ok:
                            passed_cnt += 1
                        else:
                            report.findings.append(Finding(
                                rule_id="dynamic-assertion-failed",
                                severity=Severity.ERROR.value,
                                target=name,
                                message=item.get("message") or f"动态仿真断言 `{name}` 未通过。",
                                evidence=item.get("evidence", {}),
                            ))
                    evidence["assertions"] = {
                        "source": data.get("source", "unknown"),
                        "path": str(dj),
                        "total": len(assertions),
                        "passed": passed_cnt,
                        "failed": len(assertions) - passed_cnt,
                    }

    if frames_dir is not None:
        fdir = Path(frames_dir).resolve()
        frames = sorted(
            [p for p in fdir.iterdir() if p.is_file() and p.suffix.lower() in (".png", ".bmp")]
        ) if fdir.is_dir() else []
        if len(frames) < 2:
            report.skipped_rules.append(SkippedRule(
                rule_id="dynamic-frame-delta",
                reason=f"Need at least 2 captured frames in {fdir} to verify dynamic state change (found {len(frames)}).",
                evidence={"frames_dir": str(fdir), "frame_count": len(frames)},
            ))
        else:
            report.checked_rules.append("dynamic-frame-delta")
            hashes = [{"file": f.name, "sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "bytes": f.stat().st_size} for f in frames]
            distinct = len({h["sha256"] for h in hashes})
            evidence["frames"] = {
                "frames_dir": str(fdir),
                "frame_count": len(frames),
                "distinct_frames": distinct,
                "hashes": hashes,
            }
            if distinct < 2:
                report.findings.append(Finding(
                    rule_id="dynamic-no-state-change",
                    severity=Severity.ERROR.value,
                    target=str(fdir),
                    message=f"连续抓取的 {len(frames)} 帧完全相同（SHA-256 均一致），仿真未产生任何可见动态状态变化！",
                    evidence=evidence["frames"],
                ))

    if sim_log is not None:
        lp = Path(sim_log).resolve()
        if not lp.exists():
            report.findings.append(Finding(
                rule_id="dynamic-sim-log-readable",
                severity=Severity.ERROR.value,
                target=str(lp),
                message=f"仿真日志文件不存在: {lp}",
                evidence={"path": str(lp)},
            ))
        else:
            raw_lines = lp.read_text(encoding="utf-8", errors="ignore").splitlines()
            non_empty = [(idx, line.strip()) for idx, line in enumerate(raw_lines, 1) if line.strip()]
            if not non_empty:
                report.skipped_rules.append(SkippedRule(
                    rule_id="dynamic-sim-log",
                    reason=f"Simulation log {lp.name} is empty; cannot verify simulation execution.",
                    evidence={"path": str(lp), "line_count": 0},
                ))
            else:
                report.checked_rules.append("dynamic-sim-log")
                err_hits = [{"line": ln, "text": txt} for ln, txt in non_empty if SIM_LOG_ERROR_RE.search(txt)]
                warn_hits = [
                    {"line": ln, "text": txt}
                    for ln, txt in non_empty
                    if not SIM_LOG_ERROR_RE.search(txt) and SIM_LOG_WARN_RE.search(txt)
                ]
                evidence["execution_log_clean"] = len(err_hits) == 0
                evidence["sim_log"] = {
                    "path": str(lp),
                    "line_count": len(non_empty),
                    "error_count": len(err_hits),
                    "warning_count": len(warn_hits),
                    "execution_log_clean": len(err_hits) == 0,
                    "error_samples": err_hits[:10],
                    "warning_samples": warn_hits[:10],
                }
                if err_hits:
                    report.findings.append(Finding(
                        rule_id="dynamic-sim-log-error",
                        severity=Severity.ERROR.value,
                        target=lp.name,
                        message=f"仿真日志 {lp.name} 包含 {len(err_hits)} 条致命/错误记录（首条第 {err_hits[0]['line']} 行: {err_hits[0]['text'][:100]}）。",
                        evidence=evidence["sim_log"],
                    ))
                if warn_hits:
                    report.findings.append(Finding(
                        rule_id="dynamic-sim-log-warning",
                        severity=Severity.WARNING.value,
                        target=lp.name,
                        message=f"仿真日志 {lp.name} 包含 {len(warn_hits)} 条性能/实时性告警（首条第 {warn_hits[0]['line']} 行: {warn_hits[0]['text'][:100]}）。",
                        evidence={"warning_count": len(warn_hits), "warning_samples": warn_hits[:10]},
                    ))

    if waveform_csv is not None:
        wp = Path(waveform_csv).resolve()
        if not wp.exists():
            report.findings.append(Finding(
                rule_id="dynamic-waveform-readable",
                severity=Severity.ERROR.value,
                target=str(wp),
                message=f"波形 CSV 文件不存在: {wp}",
                evidence={"path": str(wp)},
            ))
        else:
            headers: list[str] = []
            times: list[float] = []
            series: list[list[float]] = []
            with wp.open("r", encoding="utf-8", errors="ignore", newline="") as fh:
                for row in csv.reader(fh):
                    cols = [c.strip() for c in row if c.strip() != ""]
                    if len(cols) < 2:
                        continue
                    try:
                        vals = [float(c) for c in cols]
                    except ValueError:
                        if not headers:
                            headers = cols
                        continue
                    if not series:
                        series = [[] for _ in range(len(vals) - 1)]
                    if len(vals) - 1 != len(series):
                        continue
                    times.append(vals[0])
                    for idx, v in enumerate(vals[1:]):
                        series[idx].append(v)

            if len(times) < 2 or not series:
                report.findings.append(Finding(
                    rule_id="dynamic-waveform-invalid",
                    severity=Severity.ERROR.value,
                    target=wp.name,
                    message=f"波形 CSV {wp.name} 缺少足够的时间序列数值行（需 >=2 行且 >=1 个信号列）。",
                    evidence={"path": str(wp), "sample_count": len(times), "channel_count": len(series)},
                ))
            else:
                report.checked_rules.append("dynamic-waveform-csv")
                duration = max(0.0, times[-1] - times[0])
                channels: list[dict[str, Any]] = []
                for idx, vals in enumerate(series):
                    ch_name = headers[idx + 1] if len(headers) > idx + 1 else f"CH{idx + 1}"
                    vmin, vmax = min(vals), max(vals)
                    span = vmax - vmin
                    transitions = 0
                    if span > 1e-6:
                        mid = (vmin + vmax) / 2.0
                        prev_hi = vals[0] >= mid
                        for v in vals[1:]:
                            hi = v >= mid
                            if hi != prev_hi:
                                transitions += 1
                                prev_hi = hi
                    est_hz = round(transitions / (2.0 * duration), 3) if transitions >= 2 and duration > 0 else 0.0
                    channels.append({
                        "channel": ch_name,
                        "samples": len(vals),
                        "min": vmin,
                        "max": vmax,
                        "transitions": transitions,
                        "estimated_hz": est_hz,
                    })
                evidence["waveform"] = {
                    "path": str(wp),
                    "sample_count": len(times),
                    "duration_s": round(duration, 6),
                    "min_transitions_required": min_transitions,
                    "channels": channels,
                }
                if all(ch["transitions"] < min_transitions for ch in channels):
                    report.findings.append(Finding(
                        rule_id="dynamic-waveform-stuck",
                        severity=Severity.ERROR.value,
                        target=wp.name,
                        message=f"波形 {wp.name} 所有 {len(channels)} 个通道跳变次数均低于阈值 {min_transitions}（疑似信号死锁无输出）。",
                        evidence=evidence["waveform"],
                    ))

    # 铁律 1 强化：仅有干净的仿真日志（execution_log_clean）不能独立认证电路行为 PASS，
    # 必须至少具备一项真实行为证据（MCPBRIDGE 断言 / 连续帧差分 / 波形跳变）。
    has_behavioral_evidence = bool(set(report.checked_rules) & BEHAVIORAL_DYNAMIC_RULES)
    if sim_log is not None and not has_behavioral_evidence and not any(
        f.severity == Severity.ERROR.value for f in report.findings
    ):
        report.skipped_rules.append(SkippedRule(
            rule_id="dynamic-behavioral-evidence",
            reason=(
                "Simulation log contained no recognized errors (execution_log_clean=True), "
                "but log cleanliness alone cannot prove expected circuit behavior; "
                "also supply --dynamic assertions, --frames-dir, or --waveform-csv to certify PASS."
            ),
            evidence={"execution_log_clean": evidence.get("execution_log_clean", False)},
        ))

    report.evidence = evidence
    report.recompute_status()
    if report.status == VerificationStatus.PASS.value:
        report.summary = f"Dynamic verification passed ({', '.join(report.checked_rules)})."
    elif report.status == VerificationStatus.FAIL.value:
        report.summary = f"Dynamic verification failed with {report.error_count} ERROR(s)."
    elif evidence.get("execution_log_clean"):
        report.summary = (
            "Execution log has no recognized errors (execution_log_clean=True), "
            "but behavioral evidence (assertions/frames/waveform) is missing; dynamic_sim remains UNVERIFIED."
        )
    else:
        report.summary = "Dynamic verification is UNVERIFIED."
    return report


def verify_project(
    pdsprj_path: Path,
    *,
    asm_path: Path | None = None,
    sdf_path: Path | None = None,
    auto_sdf: bool = False,
    dynamic_json: Path | None = None,
    frames_dir: Path | None = None,
    sim_log: Path | None = None,
    waveform_csv: Path | None = None,
    min_transitions: int = 1,
) -> VerificationReport:
    """执行三层独立交叉校验：Layer 1 静态 (.pdsprj + .asm) + Layer 2 真实 SDF 网表 + Layer 3 动态证据。"""
    pdsprj_path = Path(pdsprj_path).resolve()
    pds_layer, devs = lint_pdsprj_report(pdsprj_path)
    layers: dict[str, LayerReport] = {"static_pdsprj": pds_layer}

    if asm_path is not None:
        layers["static_asm"] = lint_asm_report(Path(asm_path))
    else:
        layers["static_asm"] = make_unverified_layer(
            "static_asm",
            "asm-source-provided",
            "No firmware .asm source supplied; assembly checks skipped.",
        )

    resolved_sdf = Path(sdf_path) if sdf_path is not None else (find_latest_sdf() if auto_sdf else None)
    layers["netlist_sdf"] = inspect_sdf_report(
        resolved_sdf,
        project_path=pdsprj_path,
        auto_discovered=(sdf_path is None and auto_sdf),
    )
    layers["dynamic_sim"] = inspect_dynamic_report(
        dynamic_json=dynamic_json,
        frames_dir=frames_dir,
        sim_log=sim_log,
        waveform_csv=waveform_csv,
        min_transitions=min_transitions,
    )

    return VerificationReport(
        target=pdsprj_path.name,
        layers=layers,
        devices=devs,
        quirks=get_quirks(devs),
        provenance=build_provenance(
            mode="three_layer_verify",
            pdsprj_path=pdsprj_path,
            asm_path=Path(asm_path) if asm_path else None,
            sdf_path=resolved_sdf,
            dynamic_json=Path(dynamic_json) if dynamic_json else None,
            frames_dir=Path(frames_dir) if frames_dir else None,
            sim_log=Path(sim_log) if sim_log else None,
            waveform_csv=Path(waveform_csv) if waveform_csv else None,
            parameters={"auto_sdf": auto_sdf, "min_transitions": min_transitions},
        ),
        metadata={
            "mode": "three_layer_verify",
            "pdsprj_path": str(pdsprj_path),
            "asm_path": str(Path(asm_path).resolve()) if asm_path else None,
            "sdf_path": str(resolved_sdf.resolve()) if resolved_sdf and resolved_sdf.exists() else None,
            "dynamic_json": str(Path(dynamic_json).resolve()) if dynamic_json else None,
            "frames_dir": str(Path(frames_dir).resolve()) if frames_dir else None,
            "sim_log": str(Path(sim_log).resolve()) if sim_log else None,
            "waveform_csv": str(Path(waveform_csv).resolve()) if waveform_csv else None,
        },
    )


def diagnose_sdf(sdf_path: Path, *, project_path: Path | None = None) -> int:
    """兼容旧接口：打印人类可读 SDF 诊断并返回严重错误数。"""
    layer = inspect_sdf_report(sdf_path, project_path=project_path)
    report = VerificationReport(target=Path(sdf_path).name, layers={"netlist_sdf": layer})
    print(format_report_text(report, show_quirks=False))
    return layer.error_count


def run_f12_and_inspect(
    wait_ms: int = 3000,
    *,
    project_path: Path | None = None,
    asm_path: Path | None = None,
    as_json: bool = False,
    out_path: Path | None = None,
) -> int:
    """调用 gui_automation 对 Proteus 窗口按 F12 抓帧并强制验证新生成的 SDF 网表与帧差分。"""
    gui_dir = GUI_AUTOMATION_DIR
    win_ps1 = gui_dir / "win.ps1"
    frames_ps1 = gui_dir / "pds_frames.ps1"

    out = subprocess.check_output(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(win_ps1)],
        text=True,
        errors="ignore",
    )
    m = re.search(r"hwnd=(\d+)\b.*Proteus", out, re.IGNORECASE)
    if not m:
        msg = f"未找到运行中的 Proteus 窗口！请先打开工程。win.ps1 输出: {out.strip()}"
        if as_json:
            print(json.dumps({"status": VerificationStatus.UNVERIFIED.value, "reason": msg}, ensure_ascii=False, indent=2))
        else:
            print(msg)
        return 2

    hwnd = m.group(1)
    shot_dir = Path(tempfile.gettempdir()) / f"proteus_auto_frames_{int(time.time())}"
    shot_dir.mkdir(parents=True, exist_ok=True)
    trigger_ts = time.time()

    subprocess.run(
        [
            "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", str(frames_ps1),
            "-hwnd", hwnd, "-outdir", str(shot_dir),
            "-count", "2", "-ms", "1200", "-key", "123", "-delayAfterKey", str(wait_ms),
        ],
        check=False,
    )

    # 严格水位过滤：只接受本次 F12 之后新生成的 SDF，杜绝复读历史残留文件
    fresh_sdf = find_latest_sdf(min_mtime=trigger_ts - 1.0)
    if project_path is not None:
        report = verify_project(
            project_path,
            asm_path=asm_path,
            sdf_path=fresh_sdf,
            frames_dir=shot_dir,
        )
    else:
        layers = {
            "netlist_sdf": inspect_sdf_report(fresh_sdf, auto_discovered=True),
            "dynamic_sim": inspect_dynamic_report(frames_dir=shot_dir),
        }
        report = VerificationReport(
            target=f"live_proteus_hwnd_{hwnd}",
            layers=layers,
            provenance=build_provenance(
                mode="run_f12",
                sdf_path=fresh_sdf,
                frames_dir=shot_dir,
                parameters={"wait_ms": wait_ms, "hwnd": hwnd},
            ),
        )

    if out_path is not None:
        report.write_json(out_path)
    if as_json:
        print(report.to_json())
    else:
        print(format_report_text(report, show_quirks=False))

    st = report.overall_status
    if st == VerificationStatus.FAIL.value:
        return 1
    if st == VerificationStatus.UNVERIFIED.value:
        return 2
    return 0


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Proteus 真实网表 (.SDF) 诊断与三层交叉校验工具")
    sub = parser.add_subparsers(dest="cmd")

    p_sdf = sub.add_parser("sdf", help="三态诊断指定或 %%TEMP%% 最新 LISA*.SDF 网表")
    p_sdf.add_argument("path", nargs="?", help="可选：指定 .SDF / .TXT 网表路径")
    p_sdf.add_argument("--project", help="可选：对照校验的目标 .pdsprj（开启新鲜度与器件清单交叉检查）")
    p_sdf.add_argument("--json", action="store_true", help="输出结构化 JSON 报告")
    p_sdf.add_argument("--out", help="可选：将可复现的结构化 JSON 验证报告写入指定文件")
    p_sdf.add_argument("--strict", action="store_true", help="若结果为 UNVERIFIED 也返回非零退出码 (2)")

    p_ver = sub.add_parser("verify", help="执行静态 + 真实网表 + 动态仿真三层独立交叉校验")
    p_ver.add_argument("pdsprj", help="目标 .pdsprj 工程路径")
    p_ver.add_argument("--asm", help="可选：固件 .asm 路径")
    p_ver.add_argument("--sdf", help="可选：Proteus 编译导出的 .SDF / .TXT 网表路径")
    p_ver.add_argument("--auto-sdf", action="store_true", help="自动读取 %%TEMP%% 下最新 LISA*.SDF 并做新鲜度与工程一致校验")
    p_ver.add_argument("--dynamic", help="可选：动态仿真断言 JSON 路径（MCPBRIDGE 探针/测试台输出）")
    p_ver.add_argument("--frames-dir", help="可选：仿真连拍帧目录（验证动态画面状态跳变）")
    p_ver.add_argument("--sim-log", help="可选：Proteus 仿真日志文本路径（检测致命错误与实时性告警）")
    p_ver.add_argument("--waveform-csv", help="可选：Proteus 导出波形 CSV 路径（检测信号跳变、频率与死锁）")
    p_ver.add_argument("--min-transitions", type=int, default=1, help="波形最小跳变次数阈值（默认 1）")
    p_ver.add_argument("--json", action="store_true", help="输出结构化 JSON 报告")
    p_ver.add_argument("--out", help="可选：将可复现的结构化 JSON 验证报告写入指定文件")
    p_ver.add_argument("--strict", action="store_true", help="严格模式：任意层 UNVERIFIED 时返回退出码 2")
    p_ver.add_argument("--no-quirks", action="store_true", help="文本输出中省略芯片规则摘要")

    p_f12 = sub.add_parser("run-f12", help="对当前打开的 Proteus 窗口按 F12 抓帧并验证新生成的 SDF")
    p_f12.add_argument("wait_ms", nargs="?", type=int, default=3000, help="按 F12 后等待毫秒数（默认 3000）")
    p_f12.add_argument("--project", help="可选：对应的 .pdsprj 路径以启用完整三层交叉校验")
    p_f12.add_argument("--asm", help="可选：对应的 .asm 源码路径")
    p_f12.add_argument("--json", action="store_true", help="输出结构化 JSON 报告")
    p_f12.add_argument("--out", help="可选：将可复现的结构化 JSON 验证报告写入指定文件")

    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    if not args.cmd:
        parser.print_help()
        return 0

    if args.cmd == "sdf":
        auto = args.path is None
        sdf_path = Path(args.path).resolve() if args.path else find_latest_sdf()
        proj_path = Path(args.project).resolve() if args.project else None
        layer = inspect_sdf_report(sdf_path, project_path=proj_path, auto_discovered=auto)
        report = VerificationReport(
            target=sdf_path.name if sdf_path else "missing_sdf",
            layers={"netlist_sdf": layer},
            provenance=build_provenance(
                mode="sdf_inspect",
                pdsprj_path=proj_path,
                sdf_path=sdf_path,
                parameters={"auto_discovered": auto},
            ),
            metadata={"mode": "sdf_inspect", "project_path": str(proj_path) if proj_path else None},
        )
        if args.out:
            report.write_json(Path(args.out))
        if args.json:
            print(report.to_json())
        else:
            print(format_report_text(report, show_quirks=False))
        if layer.status == VerificationStatus.FAIL.value:
            return 1
        if args.strict and layer.status != VerificationStatus.PASS.value:
            return 2
        return 0

    if args.cmd == "verify":
        report = verify_project(
            Path(args.pdsprj),
            asm_path=Path(args.asm) if args.asm else None,
            sdf_path=Path(args.sdf) if args.sdf else None,
            auto_sdf=args.auto_sdf,
            dynamic_json=Path(args.dynamic) if args.dynamic else None,
            frames_dir=Path(args.frames_dir) if args.frames_dir else None,
            sim_log=Path(args.sim_log) if args.sim_log else None,
            waveform_csv=Path(args.waveform_csv) if args.waveform_csv else None,
            min_transitions=args.min_transitions,
        )
        if args.out:
            report.write_json(Path(args.out))
        if args.json:
            print(report.to_json())
        else:
            print(format_report_text(report, show_quirks=not args.no_quirks))
        st = report.overall_status
        if st == VerificationStatus.FAIL.value:
            return 1
        if args.strict and st != VerificationStatus.PASS.value:
            return 2
        return 0

    if args.cmd == "run-f12":
        return run_f12_and_inspect(
            args.wait_ms,
            project_path=Path(args.project) if args.project else None,
            asm_path=Path(args.asm) if args.asm else None,
            as_json=args.json,
            out_path=Path(args.out) if args.out else None,
        )

    return 1


if __name__ == "__main__":
    sys.exit(main())
