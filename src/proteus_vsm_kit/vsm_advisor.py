# -*- coding: utf-8 -*-
"""
Proteus VSM 按需知识顾问 + 三态可信静态审计器 (Linter) + SAMPLES / HELP 检索器

严格遵守 4 条工具可信性铁律：
  1. 三态输出：PASS / UNVERIFIED / FAIL —— 绝不把降级解析、缺失校验或跳过规则报成 PASS；
  2. 层级诚实：仅运行静态检查时，netlist_sdf 与 dynamic_sim 层显式标记为 UNVERIFIED；
  3. 规则全跟踪：每条注册规则必须显式进入 checked_rules 或带原因的 skipped_rules；
  4. 结构化证据：支持 --json 输出完整 evidence、checked_rules、skipped_rules 与 findings。

命令行用法：
  python vsm_advisor.py quirks [--json] 8086 8255A ULN2003A 7SEG-MPX6-CC
  python vsm_advisor.py lint path/to/project.pdsprj [path/to/firmware.asm] [--json] [--strict]
  python vsm_advisor.py samples [--json] 7SEG-MPX
  python vsm_advisor.py help [--json] 8086
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import struct
import sys
import zipfile
from pathlib import Path
from typing import Any

from proteus_vsm_kit.config import (
    KNOWLEDGE_DIR,
    detect_proteus_help_dir,
    ensure_mcp_on_path,
    setup_env,
)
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

REQUIRED_BUS_PINS: frozenset[str] = frozenset({"AD[0..15]", "D[0..7]"})
BUS_PIN_RE = re.compile(r"^[A-Za-z0-9_]+\[\d+\.\.\d+\]$")
POWER_NET_NAMES: frozenset[str] = frozenset({"VCC", "VDD", "+5V", "+3V3", "+3.3V", "VPP", "AVCC", "VDDA"})
GROUND_NET_NAMES: frozenset[str] = frozenset({"GND", "VSS", "0V", "AGND", "VSSA"})

STATIC_PDSPRJ_RULES: tuple[str, ...] = (
    "pdsprj-graph-completeness",
    "8086-no-hex",
    "8086-dbg-mem",
    "8086-load-seg",
    "8086-cheat-reset-cap",
    "8259-sp-en-vcc",
    "8259-trace-lag",
    "button-locked-state1",
    "uln2003-open-collector-ghosting",
    "8051-ea-vpp-gnd",
    "8051-reset-stuck-high",
    "8051-p0-open-drain",
    "avr-clkdiv8-active",
    "avr-wdton-active",
    "avr-reset-stuck-low",
    "stm32-no-raw-bin",
    "stm32-boot0-high",
    "stm32-nrst-stuck-low",
    "lcd1602-rw-floating",
    "lcd1602-control-unconnected",
    "lcd1602-data-bus-invalid",
    "lcd1602-vee-shorted-vdd",
    "unconnected-bus-pin",
    "floating-terminal",
    "layout-oob-terminal",
    "layout-wire-terminal-collision",
    "layout-label-overlap",
    "layout-terminal-symbol-collision",
)

STATIC_ASM_RULES: tuple[str, ...] = (
    "8086-missing-cpu-directive",
    "8086-wrong-org",
    "8086-strict-isa",
    "8255-bsr-lockup-bug",
)


def load_all_cards() -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    if not KNOWLEDGE_DIR.exists():
        return cards
    for fp in sorted(KNOWLEDGE_DIR.glob("*.json")):
        cards.append(json.loads(fp.read_text(encoding="utf-8")))
    return cards


def get_quirks(devices: list[str]) -> list[dict[str, Any]]:
    """按器件名列表按需筛选匹配的芯片规则卡片（Progressive Disclosure）。"""
    wanted = [d.upper() for d in devices if d]
    cards = load_all_cards()
    matched: list[dict[str, Any]] = []
    for card in cards:
        aliases = [a.upper() for a in card.get("aliases", [card["device"]])]
        if any(any(a in w or w in a for a in aliases) for w in wanted):
            matched.append(card)
    return matched


def print_quirks(devices: list[str]) -> None:
    cards = get_quirks(devices)
    if not cards:
        print(f"未在 knowledge/ 中找到匹配器件: {devices}")
        return
    for card in cards:
        ev_lvl = card.get("evidence_level", "")
        ver_list = ",".join(card.get("verified_versions", []))
        tag = f" [{ev_lvl} | verified:{ver_list}]" if ev_lvl else ""
        print(f"\n=== [{card['device']}] {card['summary']} ({card.get('model_dll', '')}){tag} ===")
        if card.get("required_properties"):
            print("  必设属性:")
            for k, v in card["required_properties"].items():
                print(f"    - {k}: {v}")
        for q in card.get("quirks", []):
            q_tag = f" ({q.get('evidence_level')}, applies:{q.get('applies_to_versions')})" if q.get("evidence_level") else ""
            print(f"  [{q['severity']}] {q['id']}{q_tag}: {q['title']}")
            print(f"          {q['detail']}")


def extract_instance_properties(raw_dsn: bytes) -> dict[str, dict[str, str]]:
    """直接从 ROOT.DSN 实例段提取每个器件位号 (如 U1/U6/K1) 的真实属性字典与器件名。"""
    result: dict[str, dict[str, str]] = {}
    marker = b"Default Font\x00COMPONENT ID"
    positions = [m.start() for m in re.finditer(re.escape(marker), raw_dsn)]
    for i, pos in enumerate(positions):
        pre = raw_dsn[max(0, pos - 60):pos]
        m_ref = re.search(rb"\x00\xff(.)([A-Za-z][A-Za-z0-9_]{0,12})", pre, re.S)
        if not m_ref:
            continue
        rlen = m_ref.group(1)[0]
        ref = m_ref.group(2)[:rlen].decode("ascii", "ignore")
        if not ref:
            continue
        end = positions[i + 1] if i + 1 < len(positions) else len(raw_dsn)
        block = raw_dsn[pos:min(end, pos + 1400)]
        p_idx = block.find(b"PROPERTIES")
        if p_idx < 0:
            continue
        prop_chunk = block[p_idx:min(len(block), p_idx + 900)]
        props: dict[str, str] = {}
        for km in re.finditer(rb"\{([A-Za-z_][A-Za-z0-9_./()\-]*)=([^}\x00-\x1f]{0,160})\}", prop_chunk):
            props[km.group(1).decode("ascii", "ignore")] = km.group(2).decode("latin-1", "ignore")
        m_val = re.search(rb"COMPONENT ID\x00{5}\xff(.)([^\x00-\x1f]{1,32})", block[:80], re.S)
        if m_val:
            vlen = m_val.group(1)[0]
            props["_VALUE"] = m_val.group(2)[:vlen].decode("latin-1", "ignore")
        if props:
            result[ref] = props
    return result


def _inspect_unknown_ranges(dsn: bytes, unknown_ranges: list[dict[str, Any]], wire_offsets: set[int]) -> list[dict[str, Any]]:
    """对未知字节区段做取证分析（例如识别手动 Proteus GUI 残留的 0x01 孤立/单端节点）。"""
    details: list[dict[str, Any]] = []
    for rng in unknown_ranges:
        start, end = int(rng["start"]), int(rng["end"])
        length = end - start
        item: dict[str, Any] = {
            "start": start,
            "end": end,
            "length": length,
            "prefix_hex": rng.get("prefix", ""),
        }
        raw = bytes(dsn[start:end])
        if length == 25 and raw[0] == 1:
            x, y, w0, w1, w2, w3 = struct.unpack("<ii4I", raw[1:])
            refs = [w for w in (w0, w1, w2, w3) if w]
            item["suspected_kind"] = "orphaned_or_endpoint_junction_0x01"
            item["position_mm"] = [round(x / 100000.0, 2), round(y / 100000.0, 2)]
            item["wire_slots"] = [w0, w1, w2, w3]
            item["degree"] = len(refs)
            item["slots_in_known_wires"] = [w in wire_offsets for w in refs]
        details.append(item)
    return details


def _build_connectivity_from_graph(
    graph: dict[str, Any],
) -> tuple[dict[tuple[str, str], list[int]], list[dict[str, Any]]]:
    """从 decode_net_objects 的电气网表构建 pin -> net_indices 与规范化网络信息。

    Proteus ISIS 网络标号大小写不敏感（例如 C1 与 c1 属于同一电气网络），
    这里在底层图基础上补充大小写无关的网络合并，与 Proteus 真实网表编译器保持一致。
    """
    terminals = graph["terminals"]
    raw_nets = graph["nets"]
    parent = list(range(len(raw_nets)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    raw_names: list[set[str]] = []
    name_owner: dict[str, int] = {}
    for idx, net in enumerate(raw_nets):
        names = {n.upper() for n in net.get("names", []) if n}
        for tidx in net.get("terminals", []):
            t = terminals[tidx]
            if t["kind"] == "ground":
                names.add("GND")
            elif t["kind"] == "power":
                names.add((t.get("name") or "VCC").upper())
            elif t.get("name"):
                names.add(t["name"].upper())
        raw_names.append(names)
        for nm in names:
            if nm in name_owner:
                union(name_owner[nm], idx)
            else:
                name_owner[nm] = idx

    merged_buckets: dict[int, dict[str, Any]] = {}
    for idx, net in enumerate(raw_nets):
        root = find(idx)
        b = merged_buckets.setdefault(root, {"names": set(), "pins": [], "wires": [], "terminals": []})
        b["names"].update(raw_names[idx])
        for p in net.get("pins", []):
            ep = tuple(p)
            if ep not in b["pins"]:
                b["pins"].append(ep)
        for w in net.get("wires", []):
            if w not in b["wires"]:
                b["wires"].append(w)
        for t in net.get("terminals", []):
            if t not in b["terminals"]:
                b["terminals"].append(t)

    pin_to_net_ids: dict[tuple[str, str], list[int]] = {}
    normalized_nets: list[dict[str, Any]] = []
    for net_idx, b in enumerate(merged_buckets.values()):
        normalized_nets.append({
            "index": net_idx,
            "names": sorted(b["names"]),
            "pins": b["pins"],
            "wires": b["wires"],
            "terminals": b["terminals"],
        })
        for ep in b["pins"]:
            pin_to_net_ids.setdefault(ep, []).append(net_idx)
    return pin_to_net_ids, normalized_nets


def _infer_device_from_raw_props(props: dict[str, str]) -> str:
    mod = props.get("MODDLL", "")
    mod_u = mod.upper()
    prim = props.get("PRIMITIVE", "")
    prim_u = prim.upper()
    mf_u = props.get("MODFILE", "").upper()
    itf_u = props.get("ITFMOD", "").upper()
    val = props.get("_VALUE", "")
    if "i8086" in mod:
        return "8086"
    if "MCS8051" in mod_u:
        return val or "80C51"
    if "AVR2" in mod_u or itf_u == "AVR":
        return val or "ATMEGA328P"
    if itf_u == "CM3STM" or "CM3_STM32" in mf_u:
        return val or "STM32F103R6"
    if "LCDALPHA" in mod_u:
        return val or "LM016L"
    if "8255" in prim:
        return "8255A"
    if "8253" in prim or val.startswith("8253"):
        return "8253A"
    if "8259" in prim or val.startswith("8259"):
        return "8259"
    if "RTSWITCH" in prim_u:
        return "BUTTON"
    if "LEDMPX" in mod_u:
        return val or "7SEG-MPX6-CC"
    if "ULN200X" in mf_u:
        return "ULN2003A"
    return val or "UNKNOWN"


def _is_8051_device(dev: str, props: dict[str, str]) -> bool:
    du = dev.upper()
    mod = str(props.get("MODDLL", "")).upper()
    return "MCS8051" in mod or any(k in du for k in ("80C51", "80C52", "8051", "AT89C51", "AT89C52", "AT89S51", "AT89S52", "80C31", "8031"))


def _is_romless_8051(dev: str) -> bool:
    du = dev.upper()
    return any(k in du for k in ("80C31", "8031", "80C32", "8032"))


def _is_avr_device(dev: str, props: dict[str, str]) -> bool:
    du = dev.upper()
    mod = str(props.get("MODDLL", "")).upper()
    itf = str(props.get("ITFMOD", "")).upper()
    return "AVR2" in mod or itf == "AVR" or du.startswith(("ATMEGA", "ATTINY", "AT90"))


def _is_stm32_device(dev: str, props: dict[str, str]) -> bool:
    du = dev.upper()
    mf = str(props.get("MODFILE", "")).upper()
    itf = str(props.get("ITFMOD", "")).upper()
    return du.startswith("STM32") or itf == "CM3STM" or "CM3_STM32" in mf


def _is_lcd1602_device(dev: str, props: dict[str, str]) -> bool:
    du = dev.upper()
    mod = str(props.get("MODDLL", "")).upper()
    return "LCDALPHA" in mod or du.startswith(("LM016", "LM044", "LM020", "LM032", "LCD1602", "HD44780"))


def lint_pdsprj_report(pdsprj_path: Path) -> tuple[LayerReport, list[str]]:
    """纯离线静态审计 .pdsprj 文件，返回严格三态 LayerReport 与检测到的器件列表。"""
    ensure_mcp_on_path()
    pdsprj_path = Path(pdsprj_path).resolve()

    report = LayerReport(layer="static_pdsprj", status=VerificationStatus.UNVERIFIED.value)
    checked: list[str] = []
    skipped: list[SkippedRule] = []
    findings: list[Finding] = []

    def mark_checked(rule_id: str) -> None:
        if rule_id not in checked:
            checked.append(rule_id)

    def mark_skipped(rule_id: str, reason: str, evidence: dict[str, Any] | None = None) -> None:
        skipped.append(SkippedRule(rule_id=rule_id, reason=reason, evidence=evidence or {}))

    if not pdsprj_path.exists():
        findings.append(Finding(
            rule_id="pdsprj-file-readable",
            severity=Severity.ERROR.value,
            target=str(pdsprj_path),
            message=f"工程文件不存在: {pdsprj_path}",
            evidence={"path": str(pdsprj_path), "exists": False},
        ))
        for r in STATIC_PDSPRJ_RULES:
            mark_skipped(r, "Project file does not exist")
        report.checked_rules = checked
        report.skipped_rules = skipped
        report.findings = findings
        report.recompute_status()
        return report, []

    try:
        with zipfile.ZipFile(pdsprj_path) as z:
            members = z.namelist()
            if "ROOT.DSN" not in members:
                raise ValueError("ZIP archive missing ROOT.DSN")
            raw_dsn = z.read("ROOT.DSN")
    except Exception as exc:
        findings.append(Finding(
            rule_id="pdsprj-file-readable",
            severity=Severity.ERROR.value,
            target=pdsprj_path.name,
            message=f"无法读取 .pdsprj 压缩归档或缺少 ROOT.DSN: {exc}",
            evidence={"path": str(pdsprj_path), "error": f"{type(exc).__name__}: {exc}"},
        ))
        for r in STATIC_PDSPRJ_RULES:
            mark_skipped(r, f"Failed to read ROOT.DSN: {type(exc).__name__}")
        report.checked_rules = checked
        report.skipped_rules = skipped
        report.findings = findings
        report.recompute_status()
        return report, []

    inst_props = extract_instance_properties(raw_dsn)

    # 1. 解析底层 Project 与二进制网络对象图（绝不静默吞异常）
    proj = None
    graph: dict[str, Any] | None = None
    entities: dict[str, Any] | None = None
    parse_error: str | None = None
    graph_error: str | None = None

    try:
        from proteus_mcp.engine.proteus_project import Project
        from proteus_mcp.engine.component_codec import _entities
        from proteus_mcp.engine.net_objects import decode_net_objects

        proj = Project(str(pdsprj_path))
        entities, _ = _entities(proj._cdb)
        try:
            graph = decode_net_objects(proj)
        except Exception as g_exc:
            graph_error = f"{type(g_exc).__name__}: {g_exc}"
    except Exception as p_exc:
        parse_error = f"{type(p_exc).__name__}: {p_exc}"

    parts_list: list[dict[str, Any]] = []
    if proj is not None:
        for comp in proj.components():
            merged_props = {**comp.get("properties", {}), **inst_props.get(comp["ref"], {})}
            parts_list.append({
                "ref": comp["ref"],
                "device": comp["device"],
                "value": comp["value"],
                "properties": merged_props,
            })
    else:
        for ref, props in inst_props.items():
            parts_list.append({
                "ref": ref,
                "device": _infer_device_from_raw_props(props),
                "value": props.get("_VALUE", ""),
                "properties": props,
            })

    parts_by_ref = {p["ref"]: p for p in parts_list}
    devs = sorted({p["device"] for p in parts_list})

    # 记录图完整性证据（铁律 1 & 4）
    graph_complete = False
    rebuild_complete = False
    unknown_details: list[dict[str, Any]] = []
    if graph is not None and proj is not None:
        wire_offsets = {w["offset"] for w in graph["wires"]}
        unknown_details = _inspect_unknown_ranges(bytes(proj._dsn), graph["unknown_ranges"], wire_offsets)
        graph_complete = bool(graph.get("complete"))
        rebuild_complete = bool(graph.get("rebuild_complete"))
        if graph_complete:
            mark_checked("pdsprj-graph-completeness")
        else:
            mark_skipped(
                "pdsprj-graph-completeness",
                (
                    f"Sheet contains {len(graph['unknown_ranges'])} unrecognized object range(s) and "
                    f"{len(graph['missing_wire_references'])} missing wire reference(s); "
                    f"static topology coverage is partial and cannot be certified PASS."
                ),
                evidence={
                    "unknown_ranges": unknown_details,
                    "missing_wire_references": graph["missing_wire_references"],
                    "rebuild_complete": rebuild_complete,
                },
            )
    else:
        reason = parse_error or graph_error or "Unknown parser failure"
        mark_skipped(
            "pdsprj-graph-completeness",
            f"Binary schematic parser degraded to raw DSN fallback: {reason}",
            evidence={"parse_error": parse_error, "graph_error": graph_error},
        )

    pin_to_net_ids: dict[tuple[str, str], list[int]] = {}
    normalized_nets: list[dict[str, Any]] = []
    if graph is not None:
        pin_to_net_ids, normalized_nets = _build_connectivity_from_graph(graph)

    def nets_for_pin(ref: str, pin: str) -> list[dict[str, Any]]:
        return [normalized_nets[i] for i in pin_to_net_ids.get((ref, pin), [])]

    def pin_names_for_ref(ref: str) -> list[str]:
        if entities is not None and ref in entities:
            return [nm for nm, _ in entities[ref]["pins"]]
        return sorted({p_ for r_, p_ in pin_to_net_ids if r_ == ref})

    def pin_net_names(ref: str, pin: str) -> list[str]:
        names: set[str] = set()
        for net in nets_for_pin(ref, pin):
            names.update(net["names"])
        return sorted(names)

    def pin_is_connected(ref: str, pin: str) -> bool:
        for net in nets_for_pin(ref, pin):
            if len(net["pins"]) >= 2:
                return True
            if set(net["names"]) & (POWER_NET_NAMES | GROUND_NET_NAMES):
                return True
        return False

    # 2. 器件属性与多芯片生态规则（即使在降级模式下也基于实例属性真实执行属性类规则）
    has_8259 = any("8259" in d.upper() for d in devs)
    has_external_rom = any(re.search(r"(?:27C?\d+|ROM|EPROM)", d.upper()) for d in devs)
    mark_checked("8086-no-hex")
    mark_checked("8086-dbg-mem")
    mark_checked("8086-load-seg")
    mark_checked("8259-trace-lag")
    mark_checked("button-locked-state1")
    mark_checked("avr-clkdiv8-active")
    mark_checked("avr-wdton-active")
    mark_checked("stm32-no-raw-bin")

    _graph_conn_rules = (
        "8086-cheat-reset-cap",
        "8259-sp-en-vcc",
        "8051-ea-vpp-gnd",
        "8051-reset-stuck-high",
        "8051-p0-open-drain",
        "avr-reset-stuck-low",
        "stm32-boot0-high",
        "stm32-nrst-stuck-low",
        "lcd1602-rw-floating",
        "lcd1602-control-unconnected",
        "lcd1602-data-bus-invalid",
        "lcd1602-vee-shorted-vdd",
    )
    if graph is not None:
        for _r in _graph_conn_rules:
            mark_checked(_r)
    else:
        reason = parse_error or graph_error or "Net graph unavailable"
        for _r in _graph_conn_rules:
            mark_skipped(_r, f"Requires decoded net connectivity ({reason})")

    for p in parts_list:
        ref, dev = p["ref"], p["device"]
        props = p["properties"]

        if dev.upper() == "8086":
            prog = str(props.get("PROGRAM", ""))
            if prog.lower().endswith(".hex"):
                findings.append(Finding(
                    rule_id="8086-no-hex",
                    severity=Severity.ERROR.value,
                    target=ref,
                    message=f"{ref} PROGRAM='{prog}' 是 .hex 格式！Proteus 8.6 i8086.DLL 不支持 .hex，请改用 .com/.bin/.exe。",
                    evidence={"ref": ref, "property": "PROGRAM", "actual": prog, "allowed_extensions": [".com", ".bin", ".exe"]},
                ))

            mem_sz = str(props.get("DBG_MEM_SIZE", "0x00000"))
            try:
                mem_val = int(mem_sz, 0)
            except ValueError:
                mem_val = 0
            if mem_val < 0x1000:
                findings.append(Finding(
                    rule_id="8086-dbg-mem",
                    severity=Severity.ERROR.value,
                    target=ref,
                    message=f"{ref} DBG_MEM_SIZE={mem_sz}（默认 0x00000 无内存），请手动设为 0x10000。",
                    evidence={"ref": ref, "property": "DBG_MEM_SIZE", "actual": mem_sz, "parsed_int": mem_val, "min_required": 0x1000},
                ))

            load_seg = str(props.get("LOAD_SEG", "0x0000"))
            try:
                seg_val = int(load_seg, 0)
            except ValueError:
                seg_val = 0
            if has_8259 and seg_val == 0:
                findings.append(Finding(
                    rule_id="8086-load-seg",
                    severity=Severity.ERROR.value,
                    target=ref,
                    message=f"{ref} LOAD_SEG={load_seg} 在存在 8259 时会覆盖 0000:0080H 中断向量表，请设为 0x0800。",
                    evidence={"ref": ref, "property": "LOAD_SEG", "actual": load_seg, "parsed_int": seg_val, "has_8259": True},
                ))

            if graph is not None:
                for net in nets_for_pin(ref, "RESET"):
                    cap_members = [
                        (mref, mpin)
                        for mref, mpin in net["pins"]
                        if mref != ref and mref in parts_by_ref and "CAP" in parts_by_ref[mref]["device"].upper()
                    ]
                    for mref, mpin in cap_members:
                        findings.append(Finding(
                            rule_id="8086-cheat-reset-cap",
                            severity=Severity.WARNING.value,
                            target=mref,
                            message=(
                                f"RESET 网络挂载了电容 {mref}：Proteus 8086 Cheat 模式下 t=0 高电平复位会跳到 FFFF:0000，"
                                f"建议移除复位电容仅保留下拉电阻。"
                            ),
                            evidence={
                                "cpu_ref": ref,
                                "capacitor_ref": mref,
                                "capacitor_pin": mpin,
                                "capacitor_device": parts_by_ref[mref]["device"],
                                "net_names": net["names"],
                            },
                        ))

        if "8259" in dev.upper():
            if graph is not None:
                sp_nets = nets_for_pin(ref, "$SP$/$EN$")
                if any("GND" in n["names"] for n in sp_nets):
                    findings.append(Finding(
                        rule_id="8259-sp-en-vcc",
                        severity=Severity.ERROR.value,
                        target=ref,
                        message=f"{ref} 的 SP#/EN# 接了 GND（从片模式），单片工作必须接 VCC！",
                        evidence={
                            "ref": ref,
                            "pin": "$SP$/$EN$",
                            "connected_net_names": [nm for n in sp_nets for nm in n["names"]],
                        },
                    ))
            tg = str(props.get("TRACE_GENERAL", "3"))
            tc = str(props.get("TRACE_COMMANDS", "3"))
            if tg not in ("0", "") or tc not in ("0", ""):
                findings.append(Finding(
                    rule_id="8259-trace-lag",
                    severity=Severity.WARNING.value,
                    target=ref,
                    message=f"{ref} 开启了 TRACE_GENERAL={tg}/TRACE_COMMANDS={tc}，高频中断时会狂刷数千条日志拖慢仿真，建议设为 0。",
                    evidence={"ref": ref, "TRACE_GENERAL": tg, "TRACE_COMMANDS": tc},
                ))

        if dev.upper() == "BUTTON":
            if str(props.get("STATE", "0")) == "1":
                findings.append(Finding(
                    rule_id="button-locked-state1",
                    severity=Severity.WARNING.value,
                    target=ref,
                    message=f"按键 {ref} 被保存为 STATE=1（按下锁死状态），开机即误触发按键！请弹起小红点或改为 STATE=0。",
                    evidence={"ref": ref, "property": "STATE", "actual": "1"},
                ))

        # --- 8051 (AT89C51 / 80C51 / MCS8051.DLL) 生态规则 ---
        if _is_8051_device(dev, props) and graph is not None:
            ref_pins = pin_names_for_ref(ref)
            if not _is_romless_8051(dev) and not has_external_rom:
                for pnm in ref_pins:
                    if pnm.upper() in ("$EA$", "EA", "EA/VPP", "$EA$/VPP", "EA/$VPP$"):
                        ea_nets = pin_net_names(ref, pnm)
                        if set(ea_nets) & GROUND_NET_NAMES:
                            findings.append(Finding(
                                rule_id="8051-ea-vpp-gnd",
                                severity=Severity.ERROR.value,
                                target=f"{ref}.{pnm}",
                                message=f"{ref} ({dev}) 的 {pnm} 接了 GND 且电路无外扩 ROM，MCS8051.DLL 会跳过片内固件导致死机！请改接 VCC。",
                                evidence={"ref": ref, "device": dev, "pin": pnm, "connected_net_names": ea_nets, "has_external_rom": False},
                            ))
            for pnm in ref_pins:
                if pnm.upper() in ("RST", "RESET", "RST/VPD"):
                    rst_nets = pin_net_names(ref, pnm)
                    if set(rst_nets) & POWER_NET_NAMES:
                        findings.append(Finding(
                            rule_id="8051-reset-stuck-high",
                            severity=Severity.ERROR.value,
                            target=f"{ref}.{pnm}",
                            message=f"{ref} ({dev}) 的高有效复位脚 {pnm} 直接短接电源 ({rst_nets})，单片机将永久锁死在复位状态！",
                            evidence={"ref": ref, "device": dev, "pin": pnm, "connected_net_names": rst_nets},
                        ))
            unpulled_p0: list[dict[str, Any]] = []
            for pnm in ref_pins:
                if not re.match(r"^P0\.[0-7](?:/.*)?$", pnm, re.IGNORECASE):
                    continue
                for net in nets_for_pin(ref, pnm):
                    other_pins = [(r_, mp_) for r_, mp_ in net["pins"] if r_ != ref]
                    if not other_pins:
                        continue
                    has_bus_latch = any(
                        r_ in parts_by_ref and any(k in parts_by_ref[r_]["device"].upper() for k in ("373", "573"))
                        for r_, _ in other_pins
                    )
                    if has_bus_latch:
                        continue
                    has_pullup = any(
                        r_ in parts_by_ref and any(k in parts_by_ref[r_]["device"].upper() for k in ("RESPACK", "RES", "PULLUP"))
                        for r_, _ in other_pins
                    )
                    if not has_pullup:
                        unpulled_p0.append({
                            "pin": pnm,
                            "net_names": net["names"],
                            "connected_pins": [f"{r_}.{mp_}" for r_, mp_ in other_pins],
                        })
            if unpulled_p0:
                pin_list = [u["pin"] for u in unpulled_p0]
                findings.append(Finding(
                    rule_id="8051-p0-open-drain",
                    severity=Severity.WARNING.value,
                    target=ref,
                    message=f"{ref} ({dev}) 开漏 P0 口 ({', '.join(pin_list[:8])}) 在通用 I/O 模式下未检测出上拉排阻 (RESPACK-8 / RES)，输出逻辑 1 会呈现灰色高阻态。",
                    evidence={"ref": ref, "device": dev, "unpulled_p0_pins": unpulled_p0},
                ))

        # --- AVR (ATmega328P / ATmega16 / AVR2.DLL) 生态规则 ---
        if _is_avr_device(dev, props):
            clkdiv8 = str(props.get("CLKDIV8", "")).strip()
            if clkdiv8 == "0":
                findings.append(Finding(
                    rule_id="avr-clkdiv8-active",
                    severity=Severity.WARNING.value,
                    target=ref,
                    message=f"{ref} ({dev}) 熔丝位 CLKDIV8=0（已编程启用 8 分频），实际主频将被除以 8 导致延时慢 8 倍与串口乱码；若非刻意分频请改为 CLKDIV8=1。",
                    evidence={"ref": ref, "device": dev, "property": "CLKDIV8", "actual": "0", "CLOCK": props.get("CLOCK", "")},
                ))
            wdton = str(props.get("WDTON", "")).strip()
            if wdton == "0":
                findings.append(Finding(
                    rule_id="avr-wdton-active",
                    severity=Severity.WARNING.value,
                    target=ref,
                    message=f"{ref} ({dev}) 熔丝位 WDTON=0（强制开启看门狗），未周期喂狗将反复复位；若无需硬件看门狗请改为 WDTON=1。",
                    evidence={"ref": ref, "device": dev, "property": "WDTON", "actual": "0"},
                ))
            if graph is not None:
                for pnm in pin_names_for_ref(ref):
                    if "RESET" in pnm.upper():
                        rst_nets = pin_net_names(ref, pnm)
                        if set(rst_nets) & GROUND_NET_NAMES:
                            findings.append(Finding(
                                rule_id="avr-reset-stuck-low",
                                severity=Severity.ERROR.value,
                                target=f"{ref}.{pnm}",
                                message=f"{ref} ({dev}) 的低有效复位脚 {pnm} 直接短接 GND ({rst_nets})，AVR 将永久停在复位状态！",
                                evidence={"ref": ref, "device": dev, "pin": pnm, "connected_net_names": rst_nets},
                            ))

        # --- STM32 (STM32F103R6/C6 / CM3_STM32*.MDF) 生态规则 ---
        if _is_stm32_device(dev, props):
            prog = str(props.get("PROGRAM", ""))
            if prog.lower().endswith(".bin"):
                findings.append(Finding(
                    rule_id="stm32-no-raw-bin",
                    severity=Severity.ERROR.value,
                    target=ref,
                    message=f"{ref} ({dev}) PROGRAM='{prog}' 是裸 .bin 格式（无 0x08000000 Flash 基址信息），Proteus Cortex-M3 请改用 .elf / .axf / .hex！",
                    evidence={"ref": ref, "device": dev, "property": "PROGRAM", "actual": prog, "allowed_extensions": [".elf", ".axf", ".hex"]},
                ))
            if graph is not None:
                for pnm in pin_names_for_ref(ref):
                    pu = pnm.upper()
                    if pu == "BOOT0":
                        b0_nets = pin_net_names(ref, pnm)
                        if set(b0_nets) & POWER_NET_NAMES:
                            findings.append(Finding(
                                rule_id="stm32-boot0-high",
                                severity=Severity.ERROR.value,
                                target=f"{ref}.{pnm}",
                                message=f"{ref} ({dev}) 的 BOOT0 直接接电源 ({b0_nets})，芯片将进入系统 Bootloader 而不执行用户 Flash 固件！请改接 GND。",
                                evidence={"ref": ref, "device": dev, "pin": pnm, "connected_net_names": b0_nets},
                            ))
                    elif pu in ("NRST", "$NRST$", "RESET", "$RESET$"):
                        nrst_nets = pin_net_names(ref, pnm)
                        if set(nrst_nets) & GROUND_NET_NAMES:
                            findings.append(Finding(
                                rule_id="stm32-nrst-stuck-low",
                                severity=Severity.ERROR.value,
                                target=f"{ref}.{pnm}",
                                message=f"{ref} ({dev}) 的低有效复位脚 {pnm} 直接短接 GND ({nrst_nets})，Cortex-M3 将永久处于复位状态！",
                                evidence={"ref": ref, "device": dev, "pin": pnm, "connected_net_names": nrst_nets},
                            ))

        # --- LCD1602 (LM016L / HD44780 / LCDALPHA.DLL) 生态规则 ---
        if _is_lcd1602_device(dev, props) and graph is not None:
            pin_map = {pnm.upper(): pnm for pnm in pin_names_for_ref(ref)}
            if "RW" in pin_map and not pin_is_connected(ref, pin_map["RW"]):
                findings.append(Finding(
                    rule_id="lcd1602-rw-floating",
                    severity=Severity.ERROR.value,
                    target=f"{ref}.{pin_map['RW']}",
                    message=f"{ref} ({dev}) 的 RW 引脚完全悬空，LCDALPHA.DLL 无法可靠写入命令/字符！只写模式请明确接 GND，或接 MCU I/O 读忙标志。",
                    evidence={"ref": ref, "device": dev, "pin": pin_map["RW"]},
                ))
            missing_ctrl = [
                pin_map[k] for k in ("RS", "E")
                if k in pin_map and not pin_is_connected(ref, pin_map[k])
            ]
            if missing_ctrl:
                findings.append(Finding(
                    rule_id="lcd1602-control-unconnected",
                    severity=Severity.ERROR.value,
                    target=ref,
                    message=f"{ref} ({dev}) 关键控制脚 {missing_ctrl} 未连接，HD44780 无法锁存任何指令或字符！",
                    evidence={"ref": ref, "device": dev, "missing_control_pins": missing_ctrl},
                ))
            data_keys = [f"D{i}" for i in range(8) if f"D{i}" in pin_map]
            if data_keys:
                connected_data = [k for k in data_keys if pin_is_connected(ref, pin_map[k])]
                missing_upper = [k for k in ("D4", "D5", "D6", "D7") if k in pin_map and k not in connected_data]
                if missing_upper:
                    findings.append(Finding(
                        rule_id="lcd1602-data-bus-invalid",
                        severity=Severity.ERROR.value,
                        target=ref,
                        message=(
                            f"{ref} ({dev}) 数据总线高 4 位缺失 {missing_upper}（当前仅连 {connected_data}）："
                            f"HD44780 无论 4 位还是 8 位模式都必须完整连接 D4~D7！"
                        ),
                        evidence={
                            "ref": ref,
                            "device": dev,
                            "connected_data_pins": connected_data,
                            "missing_upper_nibble": missing_upper,
                        },
                    ))
            if "VEE" in pin_map:
                vee_nets = pin_net_names(ref, pin_map["VEE"])
                if set(vee_nets) & POWER_NET_NAMES:
                    findings.append(Finding(
                        rule_id="lcd1602-vee-shorted-vdd",
                        severity=Severity.WARNING.value,
                        target=f"{ref}.{pin_map['VEE']}",
                        message=f"{ref} ({dev}) 对比度脚 VEE 直接短接电源 ({vee_nets})，真实硬件上对比度为 0 全空白；建议改接 10k 电位器抽头或经电阻接 GND。",
                        evidence={"ref": ref, "device": dev, "pin": pin_map["VEE"], "connected_net_names": vee_nets},
                    ))

    if b"{STATE=1}.{PRIMITIVE=PASSIVE,RTSWITCH}" in raw_dsn and not any(f.rule_id == "button-locked-state1" for f in findings):
        findings.append(Finding(
            rule_id="button-locked-state1",
            severity=Severity.WARNING.value,
            target="BUTTON",
            message="检测到工程中存在 STATE=1（锁死按下）的 BUTTON 按钮，请检查是否有按键误点小红点被锁死。",
            evidence={"source": "raw_dsn_pattern", "pattern": "{STATE=1}.{PRIMITIVE=PASSIVE,RTSWITCH}"},
        ))

    # 3. ULN2003A + 7SEG-MPX*-CC 开漏上拉检查（直接基于 decode_net_objects 电气网表，支持直连与标号）
    uln_refs = [p["ref"] for p in parts_list if "ULN2003" in p["device"].upper()]
    mpx_cc_refs = [p["ref"] for p in parts_list if "7SEG-MPX" in p["device"].upper() and "CC" in p["device"].upper()]
    if graph is not None:
        mark_checked("uln2003-open-collector-ghosting")
        if uln_refs and mpx_cc_refs:
            for mref in mpx_cc_refs:
                unpulled: list[dict[str, Any]] = []
                for d_idx in ("1", "2", "3", "4", "5", "6", "7", "8"):
                    for net in nets_for_pin(mref, d_idx):
                        members = net["pins"]
                        has_uln = any(r in uln_refs for r, _ in members)
                        has_pullup = any(
                            r in parts_by_ref and any(k in parts_by_ref[r]["device"].upper() for k in ("RESPACK", "RES", "PULLUP"))
                            for r, _ in members
                        )
                        if has_uln and not has_pullup:
                            unpulled.append({
                                "digit_pin": d_idx,
                                "net_names": net["names"],
                                "connected_pins": [f"{r}.{p_}" for r, p_ in members],
                            })
                if unpulled:
                    labels = [u["net_names"][0] if u["net_names"] else f"pin{u['digit_pin']}" for u in unpulled]
                    findings.append(Finding(
                        rule_id="uln2003-open-collector-ghosting",
                        severity=Severity.ERROR.value,
                        target=mref,
                        message=f"{mref} 公共阴极 {labels} 由开漏 ULN2003A 驱动但未接上拉排阻 (RESPACK-8 到 VCC)，仿真时所有位会同时重影！",
                        evidence={"display_ref": mref, "uln_refs": uln_refs, "unpulled_digits": unpulled},
                    ))
    else:
        mark_skipped(
            "uln2003-open-collector-ghosting",
            f"Requires decoded net connectivity ({parse_error or graph_error})",
        )

    # 4. 底层二进制指针底线：关键总线脚 wire_offset != 0 + 零悬空孤立终端 (wire == 0)
    bus_pin_evidence: list[dict[str, Any]] = []
    optional_bus_pin_evidence: list[dict[str, Any]] = []
    if proj is not None and entities is not None:
        mark_checked("unconnected-bus-pin")
        dsn = proj._dsn
        for ref, comp in proj._components.items():
            pos = comp["xy_offset"] + 25
            names = [nm for nm, _ in entities[ref]["pins"]]
            for idx, nm in enumerate(names):
                if nm in REQUIRED_BUS_PINS:
                    w_off = struct.unpack_from("<I", dsn, pos + 4 * idx)[0]
                    pin_ev = {"ref": ref, "pin": nm, "pin_index": idx, "wire_offset": w_off, "required": True}
                    bus_pin_evidence.append(pin_ev)
                    if w_off == 0:
                        findings.append(Finding(
                            rule_id="unconnected-bus-pin",
                            severity=Severity.ERROR.value,
                            target=f"{ref}.{nm}",
                            message=f"{ref}.{nm} 总线粗脚未连线 (wire_offset=0)，数据/地址总线完全断路，仿真必然无反应！",
                            evidence=pin_ev,
                        ))
                elif BUS_PIN_RE.match(nm):
                    w_off = struct.unpack_from("<I", dsn, pos + 4 * idx)[0]
                    optional_bus_pin_evidence.append({
                        "ref": ref,
                        "pin": nm,
                        "pin_index": idx,
                        "wire_offset": w_off,
                        "required": False,
                    })
    else:
        mark_skipped("unconnected-bus-pin", f"Requires Project/CDB entity table ({parse_error})")

    floating_evidence: list[dict[str, Any]] = []
    if proj is not None:
        from proteus_mcp.engine.net_objects import read_terminal

        mark_checked("floating-terminal")
        dsn = proj._dsn
        for m in re.finditer(rb"\x10.{12}[\x08-\x0f]\$TER[A-Z]+", dsn, re.DOTALL):
            try:
                t = read_terminal(dsn, m.start())
            except Exception:
                continue
            if t["wire"] == 0:
                floating_evidence.append({
                    "offset": t["offset"],
                    "kind": t["kind"],
                    "name": t["name"],
                    "position_mm": [round(t["position"][0] / 100000.0, 2), round(t["position"][1] / 100000.0, 2)],
                    "wire_offset": 0,
                })
        if floating_evidence:
            names = [f["name"] or f["kind"] for f in floating_evidence]
            findings.append(Finding(
                rule_id="floating-terminal",
                severity=Severity.ERROR.value,
                target=f"{len(floating_evidence)} terminals",
                message=(
                    f"存在 {len(floating_evidence)} 个完全悬空未接线的孤立终端"
                    f"（{', '.join(names[:10])}{' ...' if len(names) > 10 else ''}），它们没有连到任何器件或总线！"
                ),
                evidence={"count": len(floating_evidence), "terminals": floating_evidence},
            ))
    else:
        mark_skipped("floating-terminal", f"Requires binary DSN terminal scan ({parse_error})")

    # 5. 几何规范规则（蓝框越界 + 导线穿异器件终端 + 跨器件标签重叠 + 跨器件终端符号碰撞）
    if graph is not None:
        U = 100000.0
        tlist = graph["terminals"]

        # 5a. 蓝框越界检测
        mark_checked("layout-oob-terminal")
        oob_terms: list[dict[str, Any]] = []
        for t in tlist:
            contact = t.get("contact") or t["position"]
            tx = contact[0] / U
            ty = contact[1] / U
            raw_rot = t.get("rotation") or 0
            rot_deg = struct.unpack("<h", struct.pack("<H", raw_rot & 0xFFFF))[0] / 10.0
            if abs(tx) > 124.0 or ty < -88.0 or ty > 86.0 or (abs((rot_deg % 360) - 270.0) < 1.0 and ty > 83.0):
                tname = t.get("name") or t.get("kind") or "TERM"
                oob_terms.append({
                    "name": tname,
                    "kind": t.get("kind"),
                    "contact_mm": [round(tx, 2), round(ty, 2)],
                    "rotation_deg": rot_deg,
                })
        if oob_terms:
            preview = [f"{o['name']}@({o['contact_mm'][0]:.1f},{o['contact_mm'][1]:.1f})mm" for o in oob_terms[:8]]
            findings.append(Finding(
                rule_id="layout-oob-terminal",
                severity=Severity.WARNING.value,
                target=f"{len(oob_terms)} terminals",
                message=f"以下终端坐标逼近或超出蓝框安全区，可能在画布边缘被裁切：{', '.join(preview)}" + (" ..." if len(oob_terms) > 8 else ""),
                evidence={"safe_bounds_mm": {"x": [-124.0, 124.0], "y": [-88.0, 86.0], "rot270_y_max": 83.0}, "terminals": oob_terms},
            ))

        # 计算导线与终端的归属器件集合
        wire_owner: dict[int, set[str]] = {}
        for w in graph["wires"]:
            owners = {r for r, _ in w["pin_references"]}
            if owners:
                wire_owner[w["offset"]] = owners
        changed = True
        while changed:
            changed = False
            for j in graph["junctions"]:
                uni: set[str] = set()
                for woff in j["wires"]:
                    uni |= wire_owner.get(woff, set())
                for woff in j["wires"]:
                    if uni - wire_owner.get(woff, set()):
                        wire_owner[woff] = set(uni)
                        changed = True
        term_owner = {i: wire_owner.get(t["wire"], set()) for i, t in enumerate(tlist)}

        # 5b. 跨器件导线/蓝色总线穿终端区域
        mark_checked("layout-wire-terminal-collision")
        wire_hits_map: dict[str, dict[str, Any]] = {}
        for w in graph["wires"]:
            wo = wire_owner.get(w["offset"], set())
            wt = set(w["terminal_indices"])
            pts = [(pt[0] / U, pt[1] / U) for pt in w["points"]]
            for a, b in zip(pts, pts[1:]):
                wx0, wx1 = min(a[0], b[0]) - 0.3, max(a[0], b[0]) + 0.3
                wy0, wy1 = min(a[1], b[1]) - 0.3, max(a[1], b[1]) + 0.3
                for tidx, t in enumerate(tlist):
                    if tidx in wt:
                        continue
                    to = term_owner[tidx]
                    if wo and to and (wo & to):
                        continue
                    tx, ty = t["position"][0] / U, t["position"][1] / U
                    if wx0 <= tx + 1.6 and wx1 >= tx - 1.6 and wy0 <= ty + 1.6 and wy1 >= ty - 1.6:
                        kind_tag = "BUS" if w.get("bus") else "WIRE"
                        key = f"{kind_tag}{sorted(wo)}x{sorted(to)}.{t['name'] or t['kind']}"
                        wire_hits_map.setdefault(key, {
                            "wire_kind": kind_tag,
                            "wire_offset": w["offset"],
                            "wire_owners": sorted(wo),
                            "segment_mm": [[round(a[0], 2), round(a[1], 2)], [round(b[0], 2), round(b[1], 2)]],
                            "terminal_owners": sorted(to),
                            "terminal_name": t["name"] or t["kind"],
                            "terminal_pos_mm": [round(tx, 2), round(ty, 2)],
                        })
        if wire_hits_map:
            keys = list(wire_hits_map.keys())
            findings.append(Finding(
                rule_id="layout-wire-terminal-collision",
                severity=Severity.WARNING.value,
                target=f"{len(keys)} collisions",
                message=f"导线/蓝色总线穿过了其他器件的终端区域：{', '.join(keys[:8])}{' ...' if len(keys) > 8 else ''}",
                evidence={"count": len(keys), "collisions": list(wire_hits_map.values())[:20]},
            ))

        # 5c. 跨器件网络标签文字重叠
        mark_checked("layout-label-overlap")
        lbl_boxes = []
        for tidx, t in enumerate(tlist):
            nm = t["name"]
            if not nm:
                continue
            lx, ly = t["label"]["position"][0] / U, t["label"]["position"][1] / U
            w_mm = max(2.0, len(nm) * 1.55)
            lbl_boxes.append((sorted(term_owner[tidx]), nm, (lx, ly - 0.6, lx + w_mm, ly + 1.4)))
        lbl_hits_map: dict[str, dict[str, Any]] = {}
        for i in range(len(lbl_boxes)):
            oi, ni, (ax0, ay0, ax1, ay1) = lbl_boxes[i]
            for j in range(i + 1, len(lbl_boxes)):
                oj, nj, (bx0, by0, bx1, by1) = lbl_boxes[j]
                if oi and oj and (set(oi) & set(oj)):
                    continue
                if ax0 < bx1 and ax1 > bx0 and ay0 < by1 and ay1 > by0:
                    key = f"{oi}.{ni}x{oj}.{nj}"
                    lbl_hits_map.setdefault(key, {
                        "first": {"owners": oi, "name": ni, "bbox_mm": [round(ax0, 2), round(ay0, 2), round(ax1, 2), round(ay1, 2)]},
                        "second": {"owners": oj, "name": nj, "bbox_mm": [round(bx0, 2), round(by0, 2), round(bx1, 2), round(by1, 2)]},
                    })
        if lbl_hits_map:
            keys = list(lbl_hits_map.keys())
            findings.append(Finding(
                rule_id="layout-label-overlap",
                severity=Severity.WARNING.value,
                target=f"{len(keys)} overlaps",
                message=f"不同器件的网络标签文字发生重叠：{', '.join(keys[:8])}{' ...' if len(keys) > 8 else ''}",
                evidence={"count": len(keys), "overlaps": list(lbl_hits_map.values())[:20]},
            ))

        # 5d. 跨器件终端符号本体（圆圈/VCC三角/GND）碰撞检测
        mark_checked("layout-terminal-symbol-collision")
        sym_hits_map: dict[str, dict[str, Any]] = {}
        for i in range(len(tlist)):
            oi = term_owner[i]
            xi, yi = tlist[i]["position"][0] / U, tlist[i]["position"][1] / U
            for j in range(i + 1, len(tlist)):
                oj = term_owner[j]
                if oi and oj and (oi & oj):
                    continue
                xj, yj = tlist[j]["position"][0] / U, tlist[j]["position"][1] / U
                dist = math.hypot(xi - xj, yi - yj)
                if dist < 4.2:
                    ni = tlist[i]["name"] or tlist[i]["kind"]
                    nj = tlist[j]["name"] or tlist[j]["kind"]
                    key = f"{sorted(oi)}.{ni}x{sorted(oj)}.{nj}"
                    sym_hits_map.setdefault(key, {
                        "first": {"owners": sorted(oi), "name": ni, "pos_mm": [round(xi, 2), round(yi, 2)]},
                        "second": {"owners": sorted(oj), "name": nj, "pos_mm": [round(xj, 2), round(yj, 2)]},
                        "distance_mm": round(dist, 2),
                        "threshold_mm": 4.2,
                    })
        if sym_hits_map:
            keys = list(sym_hits_map.keys())
            findings.append(Finding(
                rule_id="layout-terminal-symbol-collision",
                severity=Severity.WARNING.value,
                target=f"{len(keys)} collisions",
                message=f"不同器件的终端符号（圆圈/VCC/GND）相互碰撞或粘连：{', '.join(keys[:8])}{' ...' if len(keys) > 8 else ''}",
                evidence={"count": len(keys), "collisions": list(sym_hits_map.values())[:20]},
            ))
    else:
        reason = parse_error or graph_error or "Decoded net object graph unavailable"
        for rule_id in (
            "layout-oob-terminal",
            "layout-wire-terminal-collision",
            "layout-label-overlap",
            "layout-terminal-symbol-collision",
        ):
            mark_skipped(rule_id, f"Requires decoded geometry graph ({reason})")

    report.checked_rules = checked
    report.skipped_rules = skipped
    report.findings = findings
    report.evidence = {
        "project_path": str(pdsprj_path),
        "component_count": len(parts_list),
        "devices": devs,
        "graph_decoded": graph is not None,
        "graph_complete": graph_complete,
        "rebuild_complete": rebuild_complete,
        "wire_count": len(graph["wires"]) if graph is not None else 0,
        "bus_wire_count": sum(1 for w in graph["wires"] if w.get("bus")) if graph is not None else 0,
        "junction_count": len(graph["junctions"]) if graph is not None else 0,
        "terminal_count": len(graph["terminals"]) if graph is not None else 0,
        "bus_pins": bus_pin_evidence,
        "optional_bus_pins": optional_bus_pin_evidence,
        "floating_terminal_count": len(floating_evidence),
        "unknown_ranges": unknown_details,
    }
    report.recompute_status()
    if report.status == VerificationStatus.PASS.value:
        report.summary = f"All {len(checked)} static .pdsprj rules executed with 0 errors and complete graph decoding."
    elif report.status == VerificationStatus.FAIL.value:
        report.summary = f"Detected {report.error_count} ERROR(s) and {report.warning_count} WARNING(s) in .pdsprj static audit."
    else:
        report.summary = f"Static .pdsprj audit incomplete ({len(skipped)} skipped/degraded rule(s)); cannot certify PASS."

    return report, devs


def lint_asm_report(asm_path: Path) -> LayerReport:
    """静态审计 8086 NASM 汇编源码，返回三态 LayerReport（含精确行号与源码证据）。"""
    asm_path = Path(asm_path).resolve()
    report = LayerReport(layer="static_asm", status=VerificationStatus.UNVERIFIED.value)

    if not asm_path.exists():
        report.findings.append(Finding(
            rule_id="asm-file-readable",
            severity=Severity.ERROR.value,
            target=str(asm_path),
            message=f"汇编源码文件不存在: {asm_path}",
            evidence={"path": str(asm_path), "exists": False},
        ))
        for r in STATIC_ASM_RULES:
            report.skipped_rules.append(SkippedRule(rule_id=r, reason="Assembly file does not exist"))
        report.recompute_status()
        return report

    text = asm_path.read_text(encoding="utf-8", errors="ignore")
    lines = text.splitlines()
    report.checked_rules = list(STATIC_ASM_RULES)

    if not re.search(r"(?im)^\s*CPU\s+8086\b", text):
        report.findings.append(Finding(
            rule_id="8086-missing-cpu-directive",
            severity=Severity.WARNING.value,
            target=asm_path.name,
            message="建议在汇编顶部加上 `CPU 8086`，让 NASM 在编译期自动拦截 80186+ 扩展指令。",
            evidence={"file": str(asm_path), "directive": "CPU 8086", "found": False},
        ))

    m_org = re.search(r"(?im)^\s*(ORG\s+(?:0x0?100|0?100H))\b", text)
    if m_org:
        lineno = text[:m_org.start()].count("\n") + 1
        report.findings.append(Finding(
            rule_id="8086-wrong-org",
            severity=Severity.ERROR.value,
            target=f"{asm_path.name}:{lineno}",
            message="检测到 ORG 0x0100：Proteus 8086 加载 .COM 从 IP=0x0000 启动，必须使用 ORG 0x0000！",
            evidence={"file": str(asm_path), "line": lineno, "code": m_org.group(1).strip()},
        ))

    # 预处理有效代码行 (lineno, stripped_code)
    code_lines: list[tuple[int, str]] = []
    for lineno, raw in enumerate(lines, 1):
        code = raw.split(";", 1)[0].strip()
        if not code:
            continue
        code_lines.append((lineno, code))
        m = re.match(r"(?i)^(shl|shr|sal|sar|rol|ror|rcl|rcr)\s+\w+\s*,\s*(0x[0-9a-f]+|\d+)\b", code)
        if m:
            cnt = int(m.group(2), 0)
            if cnt > 1:
                report.findings.append(Finding(
                    rule_id="8086-strict-isa",
                    severity=Severity.ERROR.value,
                    target=f"{asm_path.name}:{lineno}",
                    message=f"非法 80186 指令 `{code}`：真 8086 移位 >1 次必须先 `mov cl, {cnt}` 再 `{m.group(1)} ..., cl`！",
                    evidence={"file": str(asm_path), "line": lineno, "code": code, "mnemonic": m.group(1).lower(), "immediate": cnt},
                ))

    # 检测向 8255A 控制口写 BSR 命令（最高位为 0 的 0x00..0x7F 立即数）
    for i in range(len(code_lines) - 1):
        ln1, c1 = code_lines[i]
        ln2, c2 = code_lines[i + 1]
        if re.search(r"(?i)mov\s+dx\s*,\s*(PPI_CTL|0x0*86|0*86h)\b", c1):
            m = re.search(r"(?i)mov\s+al\s*,\s*(0x[0-9a-f]+|[0-9a-f]+h|\d+)\b", c2)
            if m:
                sval = m.group(1).lower()
                val = int(sval[:-1], 16) if sval.endswith("h") else int(sval, 0)
                if val < 0x80:
                    report.findings.append(Finding(
                        rule_id="8255-bsr-lockup-bug",
                        severity=Severity.ERROR.value,
                        target=f"{asm_path.name}:{ln2}",
                        message=f"向 8255A 控制口写入 BSR 命令 0x{val:02X}（D7=0）：在 Proteus 8.6 82XX.DLL 中会永久锁死方式 0 读写！请改直接写 PC 口 (PPI_PC)。",
                        evidence={"file": str(asm_path), "line": ln2, "dx_line": ln1, "dx_code": c1, "al_code": c2, "value_hex": f"0x{val:02X}"},
                    ))

    report.evidence = {
        "asm_path": str(asm_path),
        "line_count": len(lines),
        "code_line_count": len(code_lines),
    }
    report.recompute_status()
    if report.status == VerificationStatus.PASS.value:
        report.summary = f"All {len(report.checked_rules)} static .asm rules executed with 0 errors."
    else:
        report.summary = f"Detected {report.error_count} ERROR(s) and {report.warning_count} WARNING(s) in assembly audit."
    return report


def audit_static(pdsprj_path: Path, asm_path: Path | None = None) -> VerificationReport:
    """运行静态审计（.pdsprj + 可选 .asm），并严格声明网表层与动态层为 UNVERIFIED。"""
    pds_layer, devs = lint_pdsprj_report(pdsprj_path)
    layers: dict[str, LayerReport] = {"static_pdsprj": pds_layer}
    if asm_path is not None:
        layers["static_asm"] = lint_asm_report(asm_path)
    else:
        layers["static_asm"] = make_unverified_layer(
            "static_asm",
            "asm-source-provided",
            "No firmware .asm source was supplied; assembly rules were not checked.",
        )

    layers["netlist_sdf"] = make_unverified_layer(
        "netlist_sdf",
        "sdf-netlist-verification",
        "No compiled Proteus .SDF netlist was verified in lint-only mode; run proteus-vsm verify --sdf ...",
    )
    layers["dynamic_sim"] = make_unverified_layer(
        "dynamic_sim",
        "dynamic-simulation-verification",
        "No dynamic simulation frames or MCPBRIDGE probe assertions were verified.",
    )

    return VerificationReport(
        target=Path(pdsprj_path).name,
        layers=layers,
        devices=devs,
        quirks=get_quirks(devs),
        provenance=build_provenance(
            mode="static_lint",
            pdsprj_path=Path(pdsprj_path),
            asm_path=Path(asm_path) if asm_path else None,
            parameters={"mode": "static_lint"},
        ),
        metadata={"mode": "static_lint", "pdsprj_path": str(Path(pdsprj_path).resolve()), "asm_path": str(Path(asm_path).resolve()) if asm_path else None},
    )


# 兼容旧调用签名（返回 legacy issue dicts 列表）
def lint_pdsprj(pdsprj_path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    layer, devs = lint_pdsprj_report(pdsprj_path)
    legacy = [
        {"severity": f.severity, "rule": f.rule_id, "target": f.target, "msg": f.message, "evidence": f.evidence}
        for f in layer.findings
    ]
    return legacy, devs


def lint_asm(asm_path: Path) -> list[dict[str, Any]]:
    layer = lint_asm_report(asm_path)
    return [
        {"severity": f.severity, "rule": f.rule_id, "target": f.target, "msg": f.message, "evidence": f.evidence}
        for f in layer.findings
    ]


def search_samples(keyword: str) -> dict[str, Any]:
    """扫描本机 Proteus SAMPLES/ 目录，返回结构化三态查询结果。"""
    home, data = setup_env(require_proteus=False)
    if home is None or data is None:
        return {
            "status": VerificationStatus.UNVERIFIED.value,
            "keyword": keyword,
            "reason": "Local Proteus installation not detected (set PROTEUS_HOME to enable SAMPLES search).",
            "hits": [],
        }
    samples_dir = data / "SAMPLES"
    if not samples_dir.exists():
        samples_dir = home / "SAMPLES"
    if not samples_dir.exists():
        return {
            "status": VerificationStatus.UNVERIFIED.value,
            "keyword": keyword,
            "reason": f"SAMPLES directory not found under {home} or {data}.",
            "hits": [],
        }
    pat = keyword.encode("ascii", errors="ignore")
    hits: list[str] = []
    for root, _, files in os.walk(samples_dir):
        for fn in files:
            if not fn.lower().endswith(".pdsprj"):
                continue
            fp = Path(root) / fn
            try:
                with zipfile.ZipFile(fp) as z:
                    for name in z.namelist():
                        if name.upper().endswith(".DSN") and pat in z.read(name):
                            hits.append(str(fp))
                            break
            except Exception:
                continue
    return {
        "status": VerificationStatus.PASS.value,
        "keyword": keyword,
        "samples_dir": str(samples_dir),
        "count": len(hits),
        "hits": hits,
    }


def search_help(keyword: str) -> dict[str, Any]:
    """检索本机 Proteus HELP/*.chm 帮助文档（文件名 + 内部索引关键词匹配），无本机 Proteus 时返回 UNVERIFIED。"""
    help_dir = detect_proteus_help_dir()
    if help_dir is None:
        return {
            "status": VerificationStatus.UNVERIFIED.value,
            "keyword": keyword,
            "reason": "Local Proteus HELP/ directory not found (set PROTEUS_HOME to enable local CHM help lookup).",
            "matches": [],
        }
    kw_lower = keyword.lower()
    kw_bytes = keyword.encode("ascii", errors="ignore").lower()
    matches: list[dict[str, Any]] = []
    for chm in sorted(help_dir.glob("*.chm")):
        name_hit = kw_lower in chm.stem.lower()
        body_hit = False
        if not name_hit and kw_bytes:
            try:
                raw = chm.read_bytes().lower()
                body_hit = kw_bytes in raw
            except Exception:
                body_hit = False
        if name_hit or body_hit:
            matches.append({
                "file": chm.name,
                "path": str(chm),
                "match_type": "filename" if name_hit else "embedded_index",
                "size_bytes": chm.stat().st_size,
            })
    return {
        "status": VerificationStatus.PASS.value,
        "keyword": keyword,
        "help_dir": str(help_dir),
        "count": len(matches),
        "matches": matches,
    }


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Proteus VSM 按需知识顾问与三态静态审计器")
    sub = parser.add_subparsers(dest="cmd")

    p_q = sub.add_parser("quirks", help="按需查询芯片 VSM 踩坑规则卡片")
    p_q.add_argument("devices", nargs="*", help="器件名列表（默认 8086 8255A 8259 7SEG-MPX6-CC）")
    p_q.add_argument("--json", action="store_true", help="输出 JSON 格式")

    p_l = sub.add_parser("lint", help="三态静态审计 .pdsprj 与可选 .asm")
    p_l.add_argument("pdsprj", help="Proteus .pdsprj 工程路径")
    p_l.add_argument("asm_positional", nargs="?", help="可选：汇编 .asm 路径（位置参数写法）")
    p_l.add_argument("--asm", dest="asm_opt", help="可选：汇编 .asm 路径")
    p_l.add_argument("--json", action="store_true", help="输出结构化 JSON 报告")
    p_l.add_argument("--out", help="可选：将可复现的结构化 JSON 验证报告写入指定文件")
    p_l.add_argument("--strict", action="store_true", help="严格模式：若静态层为 UNVERIFIED 也返回非零退出码 (2)")
    p_l.add_argument("--no-quirks", action="store_true", help="文本输出中省略芯片规则摘要")

    p_s = sub.add_parser("samples", help="检索本机 Proteus 官方 SAMPLES 参考工程")
    p_s.add_argument("keyword", nargs="?", default="8086", help="检索关键字")
    p_s.add_argument("--json", action="store_true", help="输出 JSON 格式")

    p_h = sub.add_parser("help", help="检索本机 Proteus HELP/*.chm 文档")
    p_h.add_argument("keyword", help="芯片或模块关键字")
    p_h.add_argument("--json", action="store_true", help="输出 JSON 格式")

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

    if args.cmd == "quirks":
        devs = args.devices or ["8086", "8255A", "8259", "7SEG-MPX6-CC"]
        cards = get_quirks(devs)
        if args.json:
            print(json.dumps({"devices": devs, "matched_count": len(cards), "cards": cards}, ensure_ascii=False, indent=2))
        else:
            print_quirks(devs)
        return 0

    if args.cmd == "lint":
        asm_str = args.asm_opt or args.asm_positional
        report = audit_static(Path(args.pdsprj), Path(asm_str) if asm_str else None)
        if args.out:
            report.write_json(Path(args.out))
        if args.json:
            print(report.to_json())
        else:
            print(format_report_text(report, show_quirks=not args.no_quirks))
        static_st = report.to_dict()["static_status"]
        if static_st == VerificationStatus.FAIL.value:
            return 1
        if args.strict and static_st != VerificationStatus.PASS.value:
            return 2
        return 0

    if args.cmd == "samples":
        res = search_samples(args.keyword)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(f"[{res['status']}] SAMPLES search '{args.keyword}': {res.get('count', 0)} hit(s)")
            if res.get("reason"):
                print("  Reason:", res["reason"])
            for h in res.get("hits", [])[:20]:
                print(" ", h)
        return 0 if res["status"] == VerificationStatus.PASS.value else 2

    if args.cmd == "help":
        res = search_help(args.keyword)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(f"[{res['status']}] HELP search '{args.keyword}': {res.get('count', 0)} match(es)")
            if res.get("reason"):
                print("  Reason:", res["reason"])
            for m in res.get("matches", [])[:20]:
                print(f"  {m['file']} ({m['match_type']}) -> {m['path']}")
        return 0 if res["status"] == VerificationStatus.PASS.value else 2

    return 1


if __name__ == "__main__":
    sys.exit(main())
