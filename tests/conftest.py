# -*- coding: utf-8 -*-
"""pytest 公共夹具与离线测试辅助工具。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

KIT_ROOT = Path(__file__).resolve().parent.parent
if str(KIT_ROOT) not in sys.path:
    sys.path.insert(0, str(KIT_ROOT))

from config import BASE_TEMPLATE, ensure_mcp_on_path  # noqa: E402

ensure_mcp_on_path()

PASS_DIR = KIT_ROOT / "tests" / "fixtures" / "pass"
TRAFFIC_PDS = PASS_DIR / "Traffic_CLEAN.pdsprj"
TRAFFIC_ASM = PASS_DIR / "traffic.asm"
ORGAN_PDS = PASS_DIR / "Organ_CLEAN.pdsprj"
ORGAN_ASM = PASS_DIR / "organ.asm"
CLOCK_PDS = PASS_DIR / "Clock_CLEAN.pdsprj"
CLOCK_ASM = PASS_DIR / "clock.asm"


def build_valid_traffic_sdf(sdf_path: Path, *, pdsprj_path: Path = TRAFFIC_PDS) -> Path:
    """根据真实 Traffic_CLEAN.pdsprj 的器件清单构造一份格式完整的 Proteus 8.0 SDF 真实编译网表夹具。"""
    from proteus_mcp.engine.proteus_project import Project

    proj = Project(str(pdsprj_path))
    comps = proj.components()

    lines = [
        "ISIS SCHEMATIC DESCRIPTION FORMAT 8.0",
        "=====================================",
        "Design: Traffic_CLEAN.pdsprj",
        "",
        "*PARTLIST",
    ]
    for c in comps:
        ref = c["ref"]
        dev = c["device"]
        val = c["value"]
        props = c["properties"]
        kv = [f"{k}={v}" for k, v in props.items() if k in ("PROGRAM", "DBG_MEM_SIZE", "LOAD_SEG", "CLOCK", "CLOCK_EXT", "STATE")]
        row = f"{ref},{dev},{val}" + (("," + ",".join(kv)) if kv else "")
        lines.append(row)

    lines.extend(["", "*NETLIST"])
    # AD0..AD7 同时连接 U1(8086 pins 16..9), U6(8259 pins 11..4), U2(74LS373), U4(8255A), U5(8253A)
    for i in range(8):
        u1_pin = 16 - i
        u6_pin = 11 - i
        lines.extend([
            f"AD{i},5",
            f"U1,IO,{u1_pin}",
            f"U6,IO,{u6_pin}",
            f"U2,IP,{3 + i}",
            f"U4,IO,{34 - i}",
            f"U5,IO,{8 - i}",
            "",
        ])

    lines.extend([
        "RESET,3",
        "U1,IP,21",
        "U4,IP,35",
        "R13,PS,2",
        "",
        "ALE,2",
        "U1,OP,25",
        "U2,IP,11",
        "",
        "CS55,2",
        "U3,OP,15",
        "U4,IP,6",
        "",
        "GND,4,CLASS=POWER",
        "R13,PS,1",
        "U1,IP,17",
        "U2,IP,1",
        "U6,IP,14",
        "",
        "VCC,3,CLASS=POWER",
        "U1,IP,33",
        "U1,IP,22",
        "U6,IP,16",
        "",
        "*END",
    ])
    sdf_path.write_text("\n".join(lines) + "\n", encoding="latin-1")
    # 确保 SDF 时间戳不早于工程文件
    now = max(pdsprj_path.stat().st_mtime + 2.0, sdf_path.stat().st_mtime)
    os.utime(sdf_path, (now, now))
    return sdf_path


@pytest.fixture
def pass_fixtures() -> dict[str, Path]:
    return {
        "traffic_pds": TRAFFIC_PDS,
        "traffic_asm": TRAFFIC_ASM,
        "organ_pds": ORGAN_PDS,
        "organ_asm": ORGAN_ASM,
        "clock_pds": CLOCK_PDS,
        "clock_asm": CLOCK_ASM,
        "base_template": BASE_TEMPLATE,
    }
