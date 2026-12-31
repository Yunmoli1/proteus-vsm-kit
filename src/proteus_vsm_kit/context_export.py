# -*- coding: utf-8 -*-
"""
环境自检 (`doctor`) 与 LLM/Agent 电路上下文快照导出 (`context`)。

设计灵感参考：
  - Proteus 9 EDAi / ProPilot 的“项目上下文感知”思路：将原理图器件、合并网表、总线状态、
    关键属性、静态审计结论与按需芯片踩坑规则整理成一份模型无关的结构化 JSON 快照，
    供任意外部 Coding Agent（Claude / Cursor / Codex / Antigravity / 本地模型）直接消费；
  - 始终恪守 4 条工具可信性铁律：若解析不完整或缺少依赖，显式标记 UNVERIFIED/FAIL 与 skipped_rules。
"""
from __future__ import annotations

import argparse
import inspect
import json
import platform
import sys
from pathlib import Path
from typing import Any

import proteus_vsm_kit
from proteus_vsm_kit.config import (
    BASE_TEMPLATE,
    GUI_AUTOMATION_DIR,
    KNOWLEDGE_DIR,
    PACKAGE_ROOT,
    detect_proteus_data,
    detect_proteus_help_dir,
    detect_proteus_home_optional,
    ensure_mcp_on_path,
)
from proteus_vsm_kit.verification import VerificationStatus, detect_proteus_version
from proteus_vsm_kit.vsm_advisor import (
    _build_connectivity_from_graph,
    audit_static,
    get_quirks,
)


def run_doctor() -> dict[str, Any]:
    """三态环境体检：核查包资源、proteus-mcp 补丁能力（8.6 + BUS WIRE）与可选本机 Proteus 目录。"""
    knowledge_files = sorted(p.name for p in KNOWLEDGE_DIR.glob("*.json")) if KNOWLEDGE_DIR.is_dir() else []
    gui_files = sorted(p.name for p in GUI_AUTOMATION_DIR.glob("*.ps1")) if GUI_AUTOMATION_DIR.is_dir() else []
    resources_ok = (
        len(knowledge_files) >= 9
        and BASE_TEMPLATE.is_file()
        and len(gui_files) >= 30
    )

    # 检测 proteus_mcp 引擎与补丁能力（不强求本机 Proteus）
    mcp_src = ensure_mcp_on_path()
    engine_info: dict[str, Any] = {
        "importable": False,
        "source": str(mcp_src) if mcp_src else None,
        "proteus_86_filever_814_patched": False,
        "native_bus_wire_patched": False,
        "error": None,
    }
    try:
        import proteus_mcp.engine.component_codec as cc
        import proteus_mcp.engine.wire_codec as wc

        engine_info["importable"] = True
        engine_info["module_file"] = str(Path(cc.__file__).resolve())
        cc_src = inspect.getsource(cc.Circuit.__init__)
        wc_sig = inspect.signature(wc.wire_record)
        engine_info["proteus_86_filever_814_patched"] = '"814"' in cc_src or "'814'" in cc_src
        engine_info["native_bus_wire_patched"] = hasattr(cc.Circuit, "add_bus_taps") and ("bus" in wc_sig.parameters)
    except Exception as exc:
        engine_info["error"] = f"{type(exc).__name__}: {exc}"

    # 探测可选本机 Proteus 8 安装
    home = detect_proteus_home_optional()
    data = detect_proteus_data(home) if home is not None else None
    help_dir = detect_proteus_help_dir(home, data) if home is not None else None
    samples_dir = None
    if home is not None and data is not None:
        for cand in (data / "SAMPLES", home / "SAMPLES"):
            if cand.is_dir():
                samples_dir = cand
                break

    capabilities: dict[str, bool] = {
        "quirks": resources_ok,
        "asm_lint": True,
        "sdf_inspect": True,
        "dynamic_verify": True,
        "pdsprj_lint_813_plus": bool(engine_info["importable"]),
        "pdsprj_lint_86": bool(engine_info["importable"] and engine_info["proteus_86_filever_814_patched"]),
        "native_bus_build_offline": bool(
            engine_info["importable"] and engine_info["native_bus_wire_patched"] and BASE_TEMPLATE.is_file()
        ),
        "native_bus_build_from_library": bool(
            engine_info["importable"] and engine_info["native_bus_wire_patched"] and home is not None
        ),
        "local_samples_and_help": bool(samples_dir is not None or help_dir is not None),
        "live_gui_run_f12": bool(platform.system() == "Windows" and home is not None and len(gui_files) >= 30),
    }

    is_windows = platform.system() == "Windows"
    warnings: list[str] = []
    remediation: list[dict[str, Any]] = []

    if not resources_ok:
        status = VerificationStatus.FAIL.value
        warnings.append("Bundled package resources (knowledge/templates/gui_automation) are incomplete.")
        remediation.append({
            "issue": "incomplete_wheel_resources",
            "severity": "action_required",
            "impact": "Bundled chip cards, blank template, or GUI automation scripts are missing.",
            "command": "pip install --force-reinstall .",
        })
    elif not engine_info["importable"]:
        status = VerificationStatus.UNVERIFIED.value
        if is_windows:
            warnings.append(
                "proteus_mcp.engine is not installed. Pure-Python features (quirks, .asm lint, standalone .SDF, dynamic checks) "
                "still work; install the patched proteus-mcp fork for binary .pdsprj auditing and native blue-bus building."
            )
            remediation.append({
                "issue": "missing_proteus_mcp_engine",
                "severity": "action_required",
                "impact": "Binary .pdsprj static auditing (8.6 & 8.13+) and declarative blue-bus schematic builds are disabled.",
                "command": 'pip install --no-deps "git+https://github.com/Yunmoli1/proteus-mcp.git@feat/proteus-8.6-bus-wire"',
                "alternative": "set PROTEUS_MCP_SRC=<path-to-proteus-mcp>\\src",
            })
        else:
            warnings.append(
                "proteus_mcp.engine is Windows-only (uses ctypes.WinDLL). Pure-Python features (quirks, .asm lint, "
                "standalone .SDF, dynamic assertions/logs/waveforms) are fully operational on this OS."
            )
            remediation.append({
                "issue": "non_windows_engine_unavailable",
                "severity": "info",
                "impact": "Binary .pdsprj engine features require Windows; cross-platform L1-asm / L2-SDF / L3-dynamic checks work natively here.",
                "command": 'python -m pytest -m "not needs_engine" -v',
            })
    elif not (engine_info["proteus_86_filever_814_patched"] and engine_info["native_bus_wire_patched"]):
        status = VerificationStatus.UNVERIFIED.value
        warnings.append(
            "Installed proteus_mcp lacks Proteus 8.6 (FILEVER 814) and/or native BUS WIRE (add_bus_taps) patches. "
            'Install patched fork: pip install --no-deps "git+https://github.com/Yunmoli1/proteus-mcp.git@feat/proteus-8.6-bus-wire"'
        )
        remediation.append({
            "issue": "unpatched_proteus_mcp_engine",
            "severity": "action_required",
            "impact": "Proteus 8.13/8.16 basic sheets work, but Proteus 8.6 (FILEVER 814) and native blue BUS WIRE builds require the patched fork.",
            "command": 'pip install --force-reinstall --no-deps "git+https://github.com/Yunmoli1/proteus-mcp.git@feat/proteus-8.6-bus-wire"',
            "alternative": "set PROTEUS_MCP_SRC=<path-to-proteus-mcp>\\src",
        })
    else:
        status = VerificationStatus.PASS.value

    if home is None and is_windows:
        remediation.append({
            "issue": "local_proteus_not_detected",
            "severity": "optional",
            "impact": "Offline auditing, SDF/dynamic checks, and --donor-project builds work normally; set PROTEUS_HOME only for SAMPLES/HELP search, LIBRARY import, or run-f12.",
            "command": 'set PROTEUS_HOME=C:\\Program Files (x86)\\Labcenter Electronics\\Proteus 8 Professional',
        })

    proteus_version = detect_proteus_version(home) if home is not None else None
    return {
        "status": status,
        "package": {
            "name": "proteus-vsm-kit",
            "version": proteus_vsm_kit.__version__,
            "package_root": str(PACKAGE_ROOT),
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "bundled_resources": {
            "ok": resources_ok,
            "knowledge_count": len(knowledge_files),
            "knowledge_cards": knowledge_files,
            "base_template_exists": BASE_TEMPLATE.is_file(),
            "gui_automation_scripts": len(gui_files),
        },
        "engine": engine_info,
        "local_proteus": {
            "detected": home is not None,
            "version": proteus_version,
            "proteus_home": str(home) if home else None,
            "proteus_data": str(data) if data else None,
            "help_dir": str(help_dir) if help_dir else None,
            "samples_dir": str(samples_dir) if samples_dir else None,
        },
        "capabilities": capabilities,
        "remediation": remediation,
        "warnings": warnings,
    }


def export_context(
    pdsprj_path: Path,
    *,
    asm_path: Path | None = None,
    sdf_path: Path | None = None,
    include_quirks: bool = True,
) -> dict[str, Any]:
    """导出精简、结构化的电路上下文快照，供任意外部 LLM / AI Agent 消费。"""
    from proteus_vsm_kit.sim_inspector import inspect_sdf_report

    pdsprj_path = Path(pdsprj_path).resolve()
    static_report = audit_static(pdsprj_path, asm_path)
    pds_layer = static_report.layers["static_pdsprj"]

    components: list[dict[str, Any]] = []
    nets_summary: list[dict[str, Any]] = []
    context_complete = False
    parse_note: str | None = None

    ensure_mcp_on_path()
    try:
        from proteus_mcp.engine.net_objects import decode_net_objects
        from proteus_mcp.engine.proteus_project import Project

        proj = Project(str(pdsprj_path))
        graph = decode_net_objects(proj)
        context_complete = bool(graph.get("complete"))

        important_keys = (
            "PROGRAM", "CLOCK", "CLOCK_EXT", "DBG_MEM_SIZE", "LOAD_SEG",
            "STATE", "TRACE_GENERAL", "TRACE_COMMANDS", "INVERT", "TTRIGMIN",
            "CLKDIV8", "WDTON", "CKSEL", "RSTDISBL", "X2", "NUMCOLS", "NUMROWS", "TRACE",
            "MODDLL", "MODFILE", "ITFMOD", "PACKAGE",
        )
        for c in proj.components():
            filtered_props = {k: v for k, v in c.get("properties", {}).items() if k in important_keys}
            components.append({
                "ref": c["ref"],
                "device": c["device"],
                "value": c["value"],
                "position_mm": [
                    round(c["position"]["x"] / 100000.0, 2),
                    round(c["position"]["y"] / 100000.0, 2),
                ],
                "properties": filtered_props,
            })

        _, normalized_nets = _build_connectivity_from_graph(graph)
        for net in normalized_nets:
            if len(net["pins"]) <= 1 and not net["names"]:
                continue
            nets_summary.append({
                "names": net["names"],
                "pins": [f"{r}.{p}" for r, p in net["pins"]],
                "pin_count": len(net["pins"]),
            })
        nets_summary.sort(key=lambda n: (n["names"][0] if n["names"] else "~", -n["pin_count"]))
    except Exception as exc:
        parse_note = f"Degraded context snapshot (binary schematic parser unavailable or failed: {type(exc).__name__}: {exc})"

    sdf_summary: dict[str, Any] | None = None
    if sdf_path is not None:
        sdf_layer = inspect_sdf_report(Path(sdf_path), project_path=pdsprj_path)
        sdf_summary = {
            "status": sdf_layer.status,
            "error_count": sdf_layer.error_count,
            "skipped_rules": [s.to_dict() for s in sdf_layer.skipped_rules],
            "bus_pin_connectivity": sdf_layer.evidence.get("bus_pin_connectivity", {}),
            "control_nets": sdf_layer.evidence.get("control_nets", {}),
        }

    # 快照自身也遵守三态诚实原则
    if pds_layer.status == VerificationStatus.FAIL.value or (sdf_summary and sdf_summary["status"] == VerificationStatus.FAIL.value):
        snapshot_status = VerificationStatus.FAIL.value
    elif not context_complete or pds_layer.status != VerificationStatus.PASS.value or parse_note:
        snapshot_status = VerificationStatus.UNVERIFIED.value
    else:
        snapshot_status = VerificationStatus.PASS.value

    return {
        "schema_version": "1.0.0",
        "target": pdsprj_path.name,
        "snapshot_status": snapshot_status,
        "graph_complete": context_complete,
        "parse_note": parse_note,
        "devices": static_report.devices,
        "component_count": len(components),
        "components": components,
        "net_count": len(nets_summary),
        "nets": nets_summary,
        "bus_pins": pds_layer.evidence.get("bus_pins", []),
        "static_audit": {
            "static_status": static_report.to_dict()["static_status"],
            "pdsprj_status": pds_layer.status,
            "asm_status": static_report.layers["static_asm"].status,
            "findings": static_report.findings,
            "skipped_rules": static_report.skipped_rules,
        },
        "sdf_netlist": sdf_summary,
        "matched_quirks": get_quirks(static_report.devices) if include_quirks else [],
    }


def _format_doctor_text(info: dict[str, Any]) -> str:
    lines = [
        f"=== proteus-vsm-kit Doctor [{info['status']}] ===",
        f"Package  : {info['package']['name']} {info['package']['version']} (Python {info['package']['python']})",
        f"Root     : {info['package']['package_root']}",
        f"Resources: ok={info['bundled_resources']['ok']} "
        f"(knowledge={info['bundled_resources']['knowledge_count']}, "
        f"template={info['bundled_resources']['base_template_exists']}, "
        f"gui_ps1={info['bundled_resources']['gui_automation_scripts']})",
        f"Engine   : importable={info['engine']['importable']} | "
        f"8.6_patch={info['engine']['proteus_86_filever_814_patched']} | "
        f"bus_wire={info['engine']['native_bus_wire_patched']}",
        f"Proteus  : detected={info['local_proteus']['detected']} "
        f"(version={info['local_proteus'].get('version') or 'N/A'}, "
        f"home={info['local_proteus']['proteus_home'] or 'N/A'})",
    ]
    lines.append("\nCapabilities:")
    for cap, enabled in info.get("capabilities", {}).items():
        mark = "OK" if enabled else "--"
        lines.append(f"  [{mark}] {cap}")
    if info.get("remediation"):
        lines.append("\nRemediation / Next Actions:")
        for item in info["remediation"]:
            lines.append(f"  - ({item['severity']}) {item['issue']}: {item['impact']}")
            lines.append(f"      Run: {item['command']}")
            if item.get("alternative"):
                lines.append(f"      Alt: {item['alternative']}")
    elif info["warnings"]:
        lines.append("\nNotes / Action Required:")
        for w in info["warnings"]:
            lines.append(f"  - {w}")
    return "\n".join(lines)


def _format_context_text(ctx: dict[str, Any]) -> str:
    lines = [
        f"=== Circuit Context Snapshot: {ctx['target']} [{ctx['snapshot_status']}] ===",
        f"Graph Complete : {ctx['graph_complete']} | Components: {ctx['component_count']} | Active Nets: {ctx['net_count']}",
        f"Devices        : {', '.join(ctx['devices']) or '(none)'}",
    ]
    if ctx["parse_note"]:
        lines.append(f"Note           : {ctx['parse_note']}")
    lines.append(f"Static Audit   : pdsprj={ctx['static_audit']['pdsprj_status']}, asm={ctx['static_audit']['asm_status']}, findings={len(ctx['static_audit']['findings'])}")
    if ctx["bus_pins"]:
        bp_str = ", ".join(f"{b['ref']}.{b['pin']}(off={b['wire_offset']})" for b in ctx["bus_pins"])
        lines.append(f"Bus Pins       : {bp_str}")
    if ctx["components"]:
        lines.append("\nComponents:")
        for c in ctx["components"][:25]:
            props_s = " ".join(f"{k}={v}" for k, v in c["properties"].items())
            lines.append(f"  {c['ref']:6s} {c['device']:16s} @({c['position_mm'][0]:6.1f},{c['position_mm'][1]:6.1f})mm  {props_s}")
        if len(ctx["components"]) > 25:
            lines.append(f"  ... ({len(ctx['components']) - 25} more; use --json for full snapshot)")
    return "\n".join(lines)


def main_doctor(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    parser = argparse.ArgumentParser(prog="proteus-vsm doctor", description="检查包资源、底层引擎补丁与本机 Proteus 状态")
    parser.add_argument("--json", action="store_true", help="输出结构化 JSON")
    parser.add_argument("--strict", action="store_true", help="UNVERIFIED 时返回退出码 2")
    args = parser.parse_args(argv)
    info = run_doctor()
    if args.json:
        print(json.dumps(info, ensure_ascii=False, indent=2))
    else:
        print(_format_doctor_text(info))
    if info["status"] == VerificationStatus.FAIL.value:
        return 1
    if args.strict and info["status"] != VerificationStatus.PASS.value:
        return 2
    return 0


def main_context(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    parser = argparse.ArgumentParser(prog="proteus-vsm context", description="导出供 LLM / AI Agent 消费的结构化电路上下文快照")
    parser.add_argument("pdsprj", help="目标 .pdsprj 工程路径")
    parser.add_argument("--asm", help="可选：固件 .asm 源码路径")
    parser.add_argument("--sdf", help="可选：Proteus 编译导出的 .SDF 网表路径")
    parser.add_argument("--no-quirks", action="store_true", help="省略匹配的芯片踩坑卡片")
    parser.add_argument("--out", help="可选：将结构化 JSON 上下文快照写入文件")
    parser.add_argument("--json", action="store_true", help="输出结构化 JSON")
    parser.add_argument("--strict", action="store_true", help="UNVERIFIED 时返回退出码 2")
    args = parser.parse_args(argv)

    ctx = export_context(
        Path(args.pdsprj),
        asm_path=Path(args.asm) if args.asm else None,
        sdf_path=Path(args.sdf) if args.sdf else None,
        include_quirks=not args.no_quirks,
    )
    if args.out:
        dest = Path(args.out).resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(ctx, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(ctx, ensure_ascii=False, indent=2))
    else:
        print(_format_context_text(ctx))
    if ctx["snapshot_status"] == VerificationStatus.FAIL.value:
        return 1
    if args.strict and ctx["snapshot_status"] != VerificationStatus.PASS.value:
        return 2
    return 0
