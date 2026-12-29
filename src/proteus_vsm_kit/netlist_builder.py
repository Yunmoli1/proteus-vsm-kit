# -*- coding: utf-8 -*-
"""
声明式网表画图引擎 (Declarative Netlist -> Clean Proteus .pdsprj)

只需写一份简洁的 JSON 网表（定义 parts / nets / wires / power / ground / bus_taps），
脚本自动完成：
  1. 导入所需器件（支持本机 Proteus LIBRARY/*.LIB，或通过 --donor-project 纯离线导入）；
  2. 放置器件 + 贴网络标签/电源/地 + 直连导线 + 原生蓝色总线 (`Circuit.add_bus_taps`)；
  3. 自动左移朝左引脚标签避免叠字；
  4. 自动执行包围盒重叠检测、蓝框越界检测、异网端子近距检测；
  5. 保存并无损读回后自动调用 vsm_advisor 三态静态审计（支持 --json）。

命令行用法：
  python netlist_builder.py examples/netlist_demo.json [输出路径.pdsprj] [--donor-project path.pdsprj] [--json]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

from proteus_vsm_kit.config import BASE_TEMPLATE, ensure_mcp_on_path, setup_env
from proteus_vsm_kit.verification import VerificationStatus, format_report_text
from proteus_vsm_kit.vsm_advisor import audit_static

U = 100000  # 1 mm = 100000 Proteus native units


def mm(v: float) -> int:
    return int(round(v * U))


def snap254(v: float) -> float:
    return round(v / 2.54) * 2.54


def parse_endpoint(ep: Any) -> tuple[str, str]:
    """支持 'U1.AD0' 字符串或 ['U1', 'AD0'] 列表两种写法。"""
    if isinstance(ep, (list, tuple)) and len(ep) == 2:
        return str(ep[0]), str(ep[1])
    if isinstance(ep, str) and "." in ep:
        ref, pin = ep.split(".", 1)
        return ref.strip(), pin.strip()
    raise ValueError(f"无法解析引脚端点: {ep!r}（应为 'REF.PIN' 或 ['REF', 'PIN']）")


def build_from_netlist(
    spec_path: Path,
    out_path: Path | None = None,
    *,
    donor_project: Path | None = None,
    as_json: bool = False,
) -> tuple[bool, dict[str, Any]]:
    ensure_mcp_on_path()
    # 尝试探测本机 Proteus（如果未提供 donor_project 且器件未内嵌，后续 import_device 会用到）
    setup_env(require_proteus=False)
    from proteus_mcp.engine.component_codec import Circuit

    spec_path = Path(spec_path).resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    name = spec.get("name", spec_path.stem)

    if out_path is None:
        rel_out = spec.get("output", f"examples/output/{spec_path.stem}.pdsprj")
        out_path = (spec_path.parent / rel_out).resolve() if not Path(rel_out).is_absolute() else Path(rel_out)
    else:
        out_path = Path(out_path).resolve()

    resolved_donor = donor_project
    if resolved_donor is None and spec.get("donor_project"):
        dp = Path(spec["donor_project"])
        resolved_donor = (spec_path.parent / dp).resolve() if not dp.is_absolute() else dp

    template_path = Path(spec["template_project"]) if spec.get("template_project") else BASE_TEMPLATE
    if not template_path.is_absolute():
        template_path = (spec_path.parent / template_path).resolve()

    c = Circuit(template_project=str(template_path))
    errors: list[str] = []

    # 1. 导入器件（去重；优先复用模板已加载/已内嵌定义，其次 donor_project，最后本机 Proteus LIBRARY）
    imported: set[tuple[str, str | None]] = set()
    for p in spec.get("parts", []):
        dev = p["device"]
        lib = p.get("library")
        key = (dev, lib)
        if key in imported or dev in c.templates:
            continue
        imported.add(key)
        try:
            if lib and resolved_donor is None:
                c.import_device(dev, library=lib)
            else:
                try:
                    # 优先尝试模板内嵌定义或本机库
                    c.import_device(dev, library=lib)
                except Exception as first_exc:
                    if resolved_donor is not None:
                        c.import_device(dev, donor_project=str(resolved_donor))
                    else:
                        raise first_exc
        except Exception as exc:
            if dev not in c.templates:
                errors.append(f"IMPORT {dev}: {exc}")

    # 2. 摆器件
    for p in spec.get("parts", []):
        ref = p["ref"]
        dev = p["device"]
        val = p.get("value", dev)
        x_mm, y_mm = p["pos"]
        rot = int(p.get("rotation", 0))
        props = p.get("properties") or None
        try:
            c.add(dev, ref, val, mm(x_mm), mm(y_mm), rotation=rot, properties=props)
            if p.get("label_offsets"):
                c.update(ref, label_offsets={
                    k: (mm(v[0]), mm(v[1])) for k, v in p["label_offsets"].items()
                })
        except Exception as exc:
            errors.append(f"ADD {ref}({dev}): {exc}")

    # 3. 按声明式网表贴网络标签
    for net_name, endpoints in spec.get("nets", {}).items():
        for item in endpoints:
            rot = None
            if isinstance(item, dict):
                ep = parse_endpoint(item["pin"])
                rot = item.get("rotation")
            else:
                ep = parse_endpoint(item)
            try:
                c.add_terminal("label", net_name, pin=ep, rotation=rot)
            except Exception as exc:
                errors.append(f"NET {net_name} {ep}: {exc}")

    # 4. 电源 / 地
    for item in spec.get("power", []):
        if isinstance(item, dict):
            ep = parse_endpoint(item["pin"])
            rail = item.get("rail", "VCC")
        else:
            ep = parse_endpoint(item)
            rail = "VCC"
        try:
            c.add_terminal("power", rail, pin=ep)
        except Exception as exc:
            errors.append(f"PWR {rail} {ep}: {exc}")

    for item in spec.get("ground", []):
        ep = parse_endpoint(item)
        try:
            c.add_terminal("ground", "", pin=ep)
        except Exception as exc:
            errors.append(f"GND {ep}: {exc}")

    # 5. 两点直连导线
    for pair in spec.get("wires", []):
        ep1, ep2 = parse_endpoint(pair[0]), parse_endpoint(pair[1])
        try:
            c.connect(ep1, ep2)
        except Exception as exc:
            errors.append(f"WIRE {ep1}-{ep2}: {exc}")

    # 6. 原生蓝色总线 + 绿线分叉（Circuit.add_bus_taps，彻底告别悬空孤立圆圈！）
    for bt in spec.get("bus_taps", []):
        ref = bt["ref"]
        pin_name = bt["pin"]
        prefix = bt.get("prefix", "AD")
        start_idx = int(bt.get("start", 0))
        count = int(bt.get("count", 8))
        pitch = float(bt.get("pitch_mm", 2.54))
        y_even = float(bt.get("y_even_mm", 7.62))
        y_odd = float(bt.get("y_odd_mm", 12.70))
        rot_deg = int(bt.get("rotation", 270))
        bus_label = bt.get("bus_label") or (pin_name if "[" in pin_name else f"{prefix}[{start_idx}..{start_idx + count - 1}]")
        try:
            target = next((p for p in c.pins(ref) if p["name"] == pin_name), None)
            if not target:
                errors.append(f"BUS_TAP {ref}.{pin_name}: 未找到引脚")
                continue
            bx = target["position"][0] / U
            by = target["position"][1] / U
            dx = target["direction"][0]
            step_sign = -1.0 if dx < 0 else 1.0
            start_x = snap254(bx + step_sign * float(bt.get("lead_mm", 5.08)))
            tap_specs = [
                (
                    f"{prefix}{start_idx + i}",
                    (mm(start_x + step_sign * i * pitch), mm(snap254(by + (y_even if i % 2 == 0 else y_odd)))),
                    rot_deg,
                )
                for i in range(count)
            ]
            lbl_pos = bt.get("label_position")
            if lbl_pos is not None:
                lbl_xy = (mm(float(lbl_pos[0])), mm(float(lbl_pos[1])))
            else:
                lbl_x = start_x + step_sign * (11.0 if pin_name == "D[0..7]" else 4.0)
                lbl_xy = (mm(lbl_x), mm(by - 3.6))
            c.add_bus_taps((ref, pin_name), bus_label, tap_specs, label_position=lbl_xy)
        except Exception as exc:
            errors.append(f"BUS_TAP {ref}.{pin_name}: {exc}")

    # 7. 自动左移朝左引脚标签，避免叠字
    pin_map = {(part["ref"], p["name"]): p for part in c._parts for p in c.pins(part["ref"])}
    for t in c._terminals:
        ep = t.get("pin")
        if not ep or ep not in pin_map:
            continue
        # 跳过 add_bus_taps 已经精确排布的垂直总线分叉终端
        if t.get("preserve_geometry"):
            continue
        p = pin_map[ep]
        dx, dy = p["direction"]
        kind, tname = t.get("kind"), t.get("name", "")
        px, py = p["position"]
        if dx == 1 and dy == 0 and kind == "power" and tname:
            t["label"] = {"position": (px + mm(11.5), py - mm(0.8))}
        elif dx == -1 and dy == 0 and kind in ("label", "power") and tname:
            contact_x = px - mm(5.08)
            lx = contact_x - mm((6.8 + len(tname) * 1.85) if kind == "label" else 11.8)
            t["label"] = {"position": (lx, py - mm(0.8))}

    # 8. 几何碰撞 & 蓝框越界检测
    boxes: dict[str, tuple[float, float, float, float]] = {}
    for part in c._parts:
        ref, dev = part["ref"], part["device"]
        ps = c.pins(ref)
        vis_ps = [
            p for p in ps
            if not (dev in ("74LS373", "74LS138", "8255A", "8253A", "ULN2003A") and p["name"] in ("VCC", "VDD", "GND"))
        ] or ps
        xs = [p["position"][0] / U for p in vis_ps]
        ys = [p["position"][1] / U for p in vis_ps]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        if dev in ("7SEG-MPX6-CC", "7SEG-MPX2-CC"):
            x0 -= 3.0; x1 += 5.0; y1 += 36.0
        elif dev == "RESPACK-8":
            x1 += 6.0; y0 -= 2.0; y1 += 2.0
        elif dev in ("RESISTOR", "BUTTON", "CAPACITOR", "LED-RED", "LED-YELLOW", "LED-GREEN"):
            x0 -= 2.0; x1 += 2.0; y0 -= 1.0; y1 += 1.0
        boxes[ref] = (x0, y0, x1, y1)

    refs = list(boxes.keys())
    overlaps = [
        [refs[i], refs[j]]
        for i in range(len(refs)) for j in range(i + 1, len(refs))
        if boxes[refs[i]][0] < boxes[refs[j]][2] and boxes[refs[i]][2] > boxes[refs[j]][0]
        and boxes[refs[i]][1] < boxes[refs[j]][3] and boxes[refs[i]][3] > boxes[refs[j]][1]
    ]
    oob = [r for r, (x0, y0, x1, y1) in boxes.items() if x0 < -128 or x1 > 128 or y0 < -94 or y1 > 94]

    # 9. 保存并无损读回校验 + 自动运行三态 VSM 静态审计
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if errors:
        payload = {
            "name": name,
            "output": str(out_path),
            "build_status": VerificationStatus.FAIL.value,
            "errors": errors,
            "overlaps": overlaps,
            "oob": oob,
        }
        if as_json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"=== 声明式网表出图失败: {name} ===")
            for e in errors:
                print("  [ERR]", e)
        return False, payload

    c.save(str(out_path), overwrite=True)
    d = Circuit.open(str(out_path))
    terms = d.terminals()
    near = [
        [terms[i]["pin"], terms[j]["pin"]]
        for i in range(len(terms)) for j in range(i + 1, len(terms))
        if (terms[i].get("name") or terms[i].get("kind")) != (terms[j].get("name") or terms[j].get("kind"))
        and math.hypot(
            terms[i]["position"][0] - terms[j]["position"][0],
            terms[i]["position"][1] - terms[j]["position"][1],
        ) / U < 2.2
    ]

    vsm_report = audit_static(out_path)
    pds_status = vsm_report.layers["static_pdsprj"].status

    ok = (
        not errors
        and not overlaps
        and not oob
        and not near
        and pds_status == VerificationStatus.PASS.value
    )

    payload = {
        "name": name,
        "output": str(out_path),
        "size_bytes": out_path.stat().st_size,
        "build_status": VerificationStatus.PASS.value if ok else (
            VerificationStatus.FAIL.value if (errors or pds_status == VerificationStatus.FAIL.value) else VerificationStatus.UNVERIFIED.value
        ),
        "geometry": {
            "parts": len(d._parts),
            "wires": len(d._connections),
            "terminals": len(terms),
            "overlaps": overlaps,
            "oob": oob,
            "near_terminals": near,
        },
        "errors": errors,
        "audit": vsm_report.to_dict(),
    }

    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"=== 声明式网表出图: {name} ===")
        print(f"输出文件 : {out_path} ({out_path.stat().st_size} bytes)")
        print(
            f"几何校验 : parts={len(d._parts)} wires={len(d._connections)} terms={len(terms)} | "
            f"err={len(errors)} overlap={len(overlaps)} oob={len(oob)} near={len(near)}"
        )
        for o in overlaps:
            print("  [OVERLAP]", o)
        for r in oob:
            print("  [OOB]", r)
        print()
        print(format_report_text(vsm_report, show_quirks=True))

    return ok, payload


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    parser = argparse.ArgumentParser(description="声明式 JSON 网表 -> Proteus 8.6 .pdsprj 原生蓝总线建图与三态审计")
    parser.add_argument("spec", help="声明式 JSON 网表文件路径")
    parser.add_argument("output", nargs="?", help="可选：输出 .pdsprj 路径")
    parser.add_argument("--donor-project", help="可选：纯离线导入器件定义的参考 .pdsprj（无需本机安装 Proteus）")
    parser.add_argument("--json", action="store_true", help="输出结构化 JSON 报告")
    args = parser.parse_args(argv)

    ok, _ = build_from_netlist(
        Path(args.spec),
        Path(args.output) if args.output else None,
        donor_project=Path(args.donor_project) if args.donor_project else None,
        as_json=args.json,
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
