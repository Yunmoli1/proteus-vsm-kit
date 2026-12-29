# -*- coding: utf-8 -*-
"""
纯离线 Proteus .pdsprj 矢量预览渲染器 (SVG)

直接从 .pdsprj 二进制坐标、器件引脚外框、原生绿色导线、原生蓝色 BUS WIRE 与 0x01 分叉节点
渲染清晰美观的高清矢量 SVG 预览图（自带浅色卡片背景，完美适配 GitHub 亮/暗主题）。

用法：
  python examples/render_preview_svg.py tests/fixtures/pass/Traffic_CLEAN.pdsprj docs/assets/traffic_preview.svg
"""
from __future__ import annotations

import html
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from proteus_vsm_kit.config import ensure_mcp_on_path

ensure_mcp_on_path()

from proteus_mcp.engine.net_objects import decode_net_objects
from proteus_mcp.engine.pin_geometry import symbol_pins, transform
from proteus_mcp.engine.proteus_project import Project
from proteus_vsm_kit.vsm_advisor import lint_pdsprj_report

U = 100000.0  # 1 mm = 100000 Proteus native units


def render_pdsprj_svg(pdsprj_path: Path, out_svg: Path, *, title: str | None = None) -> Path:
    pdsprj_path = Path(pdsprj_path).resolve()
    out_svg = Path(out_svg).resolve()
    proj = Project(str(pdsprj_path))
    graph = decode_net_objects(proj)
    static_layer, _ = lint_pdsprj_report(pdsprj_path)

    # Proteus A4 蓝框近似尺寸: x in [-132, 132] mm, y in [-96, 96] mm (Y 轴向上)
    min_x, max_x = -134.0, 134.0
    min_y, max_y = -98.0, 98.0

    scale = 4.6  # px per mm -> ~1233 x 902 px
    pad_l, pad_r, pad_t, pad_b = 26.0, 26.0, 56.0, 44.0
    sheet_w = (max_x - min_x) * scale
    sheet_h = (max_y - min_y) * scale
    svg_w = int(round(sheet_w + pad_l + pad_r))
    svg_h = int(round(sheet_h + pad_t + pad_b))

    def sx(x_mm: float) -> float:
        return pad_l + (x_mm - min_x) * scale

    def sy(y_mm: float) -> float:
        # Proteus Y 向上，SVG Y 向下
        return pad_t + (max_y - y_mm) * scale

    parts_svg: list[str] = []
    wires_svg: list[str] = []
    bus_svg: list[str] = []
    junctions_svg: list[str] = []
    terms_svg: list[str] = []

    # 1. 器件包围盒（从真实引脚坐标计算）
    for ref, comp in proj._components.items():
        x, y, rot = struct.unpack_from("<iiI", proj._dsn, comp["xy_offset"])
        dev = comp["fields"][2]["text"]
        val = comp["fields"][1]["text"]
        sym = comp["symbol"]
        try:
            pins = symbol_pins(proj._dsn, sym)
            pts = []
            for p in pins:
                if dev in ("74LS373", "74LS138", "8255A", "8253A", "ULN2003A") and p["name"] in ("VCC", "VDD", "GND"):
                    continue
                ax, ay = transform(p["anchor"], rot)
                tx, ty = transform(p["tip"], rot)
                pts.append(((x + ax) / U, (y + ay) / U))
                pts.append(((x + tx) / U, (y + ty) / U))
            if not pts:
                pts = [(x / U, y / U)]
        except Exception:
            pts = [(x / U, y / U)]

        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        x0, x1 = min(xs), max(xs)
        y0, y1 = min(ys), max(ys)

        # 微调体框让芯片本体视觉饱满但不过大
        if "7SEG-MPX" in dev.upper():
            x0 -= 1.5; x1 += 2.5; y1 += 20.0
        elif "7SEG" in dev.upper():
            x0 -= 2.0; x1 += 8.0; y0 -= 1.0; y1 += 10.0
        elif x1 - x0 < 3.5:
            x0 -= 2.2; x1 += 2.2
        if y1 - y0 < 3.5:
            y0 -= 1.8; y1 += 1.8

        rx, ry = sx(x0), sy(y1)
        rw, rh = max(12.0, (x1 - x0) * scale), max(10.0, (y1 - y0) * scale)

        is_ic = dev.upper() in ("8086", "8255A", "8253A", "8259", "74LS373", "74LS138", "ULN2003A")
        is_led = "LED" in dev.upper() or "7SEG" in dev.upper()
        fill = "#FEF9E7" if is_ic else ("#FEE2E2" if "RED" in dev.upper() else ("#FEF3C7" if "YELLOW" in dev.upper() else ("#DCFCE7" if "GREEN" in dev.upper() or "GRN" in dev.upper() else "#F8FAFC")))
        if "7SEG-MPX" in dev.upper():
            fill = "#1E293B"
        stroke = "#1E3A5F" if is_ic else ("#B91C1C" if is_led else "#475569")
        text_color = "#F8FAFC" if "7SEG-MPX" in dev.upper() else "#0F172A"
        sub_color = "#94A3B8" if "7SEG-MPX" in dev.upper() else "#475569"

        parts_svg.append(
            f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{rh:.1f}" rx="3" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="1.35" />'
        )
        cx, cy = rx + rw / 2.0, ry + rh / 2.0
        if is_ic or "7SEG" in dev.upper() or dev.upper() in ("RESPACK-8", "SOUNDER", "CLOCK"):
            parts_svg.append(
                f'<text x="{cx:.1f}" y="{cy - 2.5:.1f}" text-anchor="middle" '
                f'font-size="10.5" font-weight="700" fill="{text_color}">{html.escape(ref)}</text>'
            )
            parts_svg.append(
                f'<text x="{cx:.1f}" y="{cy + 9.5:.1f}" text-anchor="middle" '
                f'font-size="8.5" fill="{sub_color}">{html.escape(dev if is_ic else val)}</text>'
            )
        else:
            parts_svg.append(
                f'<text x="{cx:.1f}" y="{cy + 3.0:.1f}" text-anchor="middle" '
                f'font-size="7.8" font-weight="600" fill="{text_color}">{html.escape(ref)}</text>'
            )

    # 2. 导线（普通绿线 vs 原生蓝色 BUS WIRE）
    bus_count = 0
    for w in graph["wires"]:
        pts_str = " ".join(f"{sx(pt[0] / U):.1f},{sy(pt[1] / U):.1f}" for pt in w["points"])
        if w.get("bus"):
            bus_count += 1
            bus_svg.append(
                f'<polyline points="{pts_str}" fill="none" stroke="#1D4ED8" stroke-width="3.6" '
                f'stroke-linecap="round" stroke-linejoin="round" />'
            )
            for lbl in w.get("labels", []):
                lx, ly = sx(lbl["position"][0] / U), sy(lbl["position"][1] / U)
                bus_svg.append(
                    f'<text x="{lx:.1f}" y="{ly:.1f}" font-size="10" font-weight="700" '
                    f'fill="#1D4ED8">{html.escape(lbl["text"])}</text>'
                )
        else:
            wires_svg.append(
                f'<polyline points="{pts_str}" fill="none" stroke="#15803D" stroke-width="1.35" '
                f'stroke-linecap="round" stroke-linejoin="round" />'
            )

    # 3. 0x01 分叉节点
    for j in graph["junctions"]:
        jx, jy = sx(j["position"][0] / U), sy(j["position"][1] / U)
        junctions_svg.append(f'<circle cx="{jx:.1f}" cy="{jy:.1f}" r="3.1" fill="#1D4ED8" stroke="#FFFFFF" stroke-width="0.9" />')

    # 4. 终端（网络标号 / VCC / GND）
    for t in graph["terminals"]:
        pos = t.get("contact") or t["position"]
        tx, ty = sx(pos[0] / U), sy(pos[1] / U)
        kind = t["kind"]
        if kind == "ground":
            terms_svg.append(
                f'<g stroke="#0F766E" stroke-width="1.2">'
                f'<line x1="{tx - 4.5:.1f}" y1="{ty:.1f}" x2="{tx + 4.5:.1f}" y2="{ty:.1f}" />'
                f'<line x1="{tx - 2.8:.1f}" y1="{ty + 2.4:.1f}" x2="{tx + 2.8:.1f}" y2="{ty + 2.4:.1f}" />'
                f'</g>'
            )
        elif kind == "power":
            terms_svg.append(
                f'<polygon points="{tx:.1f},{ty - 5.2:.1f} {tx - 3.6:.1f},{ty + 1.2:.1f} {tx + 3.6:.1f},{ty + 1.2:.1f}" '
                f'fill="#DC2626" opacity="0.88" />'
            )
        else:
            terms_svg.append(f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="2.0" fill="#FFFFFF" stroke="#15803D" stroke-width="1.1" />')
            nm = t.get("name", "")
            if nm:
                lx, ly = sx(t["label"]["position"][0] / U), sy(t["label"]["position"][1] / U)
                terms_svg.append(
                    f'<text x="{lx:.1f}" y="{ly:.1f}" font-size="6.8" fill="#334155">{html.escape(nm)}</text>'
                )

    # 5. 组装完整 SVG
    header_title = title or f"{pdsprj_path.name} — Decoded Proteus 8.6 Schematic Preview"
    status_badge_color = "#15803D" if static_layer.status == "PASS" else ("#B45309" if static_layer.status == "UNVERIFIED" else "#B91C1C")
    footer_text = (
        f"Rendered directly from {pdsprj_path.name} binary geometry  |  "
        f"Parts: {len(proj._components)}  |  Wires: {len(graph['wires'])}  |  "
        f"Native BUS WIRE: {bus_count}  |  0x01 Junctions: {len(graph['junctions'])}  |  "
        f"Terminals: {len(graph['terminals'])}  |  Static Audit: {static_layer.status}"
    )

    frame_x, frame_y = sx(-127.0), sy(90.0)
    frame_w, frame_h = 254.0 * scale, 180.0 * scale

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {svg_w} {svg_h}" width="{svg_w}" height="{svg_h}">
  <style>
    text {{ font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif; }}
  </style>
  <rect width="100%" height="100%" fill="#FAFBFD" rx="12" />
  <!-- Top Header -->
  <text x="{pad_l:.0f}" y="30" font-size="16" font-weight="700" fill="#0F172A">{html.escape(header_title)}</text>
  <g transform="translate({svg_w - 270}, 12)">
    <rect width="244" height="24" rx="12" fill="{status_badge_color}" />
    <text x="122" y="16" text-anchor="middle" font-size="11" font-weight="700" fill="#FFFFFF">static_pdsprj: {static_layer.status} ({static_layer.error_count} ERR)</text>
  </g>
  <!-- Legend -->
  <g transform="translate({pad_l:.0f}, 42)" font-size="10.5" fill="#475569">
    <line x1="0" y1="0" x2="18" y2="0" stroke="#1D4ED8" stroke-width="3.6" stroke-linecap="round" />
    <text x="24" y="3.5">Native BUS WIRE + 0x01 Junction</text>
    <line x1="210" y1="0" x2="228" y2="0" stroke="#15803D" stroke-width="1.6" />
    <text x="234" y="3.5">Signal Wire / Net Label</text>
    <polygon points="374,-4 370,3 378,3" fill="#DC2626" />
    <text x="384" y="3.5">VCC</text>
    <line x1="422" y1="0" x2="432" y2="0" stroke="#0F766E" stroke-width="1.6" />
    <text x="438" y="3.5">GND</text>
  </g>
  <!-- Proteus Sheet Border (A4 Safe Frame) -->
  <rect x="{frame_x:.1f}" y="{frame_y:.1f}" width="{frame_w:.1f}" height="{frame_h:.1f}"
        fill="#FFFFFF" stroke="#2563EB" stroke-width="1.5" stroke-dasharray="6,3" rx="2" />
  <g id="parts">
    {chr(10).join("    " + s for s in parts_svg)}
  </g>
  <g id="wires">
    {chr(10).join("    " + s for s in wires_svg)}
  </g>
  <g id="bus_wires">
    {chr(10).join("    " + s for s in bus_svg)}
  </g>
  <g id="junctions">
    {chr(10).join("    " + s for s in junctions_svg)}
  </g>
  <g id="terminals">
    {chr(10).join("    " + s for s in terms_svg)}
  </g>
  <!-- Footer -->
  <text x="{pad_l:.0f}" y="{svg_h - 15}" font-size="11" fill="#64748B">{html.escape(footer_text)}</text>
</svg>
'''
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    out_svg.write_text(svg, encoding="utf-8")
    return out_svg


def main() -> int:
    if len(sys.argv) < 3:
        print("用法: python examples/render_preview_svg.py <input.pdsprj> <output.svg> [title]")
        return 1
    title = sys.argv[3] if len(sys.argv) >= 4 else None
    out = render_pdsprj_svg(Path(sys.argv[1]), Path(sys.argv[2]), title=title)
    print(f"Rendered: {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
