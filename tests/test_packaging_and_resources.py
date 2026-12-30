# -*- coding: utf-8 -*-
"""
跨平台（Ubuntu / Windows 通用）包结构、wheel 内置资源与纯 Python 核心回归测试。
本文件不依赖 Windows 专属的 proteus_mcp.engine，确保任意平台下均 100% 通过。
"""
from __future__ import annotations

import json
from pathlib import Path

import proteus_vsm_kit
from proteus_vsm_kit import cli, sim_inspector, verification, vsm_advisor
from proteus_vsm_kit.config import (
    BASE_TEMPLATE,
    GUI_AUTOMATION_DIR,
    KNOWLEDGE_DIR,
    PACKAGE_ROOT,
)


def test_package_resources_bundled_inside_package_root():
    assert proteus_vsm_kit.__version__
    assert PACKAGE_ROOT.is_dir()

    cards = sorted(p.name for p in KNOWLEDGE_DIR.glob("*.json"))
    assert {
        "8086.json",
        "8255A.json",
        "8253A.json",
        "8259.json",
        "7SEG-MPX.json",
        "8051.json",
        "AVR.json",
        "STM32.json",
        "LCD1602.json",
    } <= set(cards)

    assert BASE_TEMPLATE.is_file()
    assert BASE_TEMPLATE.stat().st_size > 1000

    ps1_names = {p.name for p in GUI_AUTOMATION_DIR.glob("*.ps1")}
    assert {"win.ps1", "pds_frames.ps1", "shot3.ps1"} <= ps1_names


def test_cli_quirks_json_and_help(capsys):
    rc = cli.main(["quirks", "--json", "8086", "8255A", "ULN2003A"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["matched_count"] == 3
    devs = {c["device"] for c in payload["cards"]}
    assert devs == {"8086", "8255A", "7SEG-MPX"}

    rc_help = cli.main(["--help"])
    assert rc_help == 0
    assert "proteus-vsm" in capsys.readouterr().out


def test_verification_combine_statuses_iron_rule_1():
    assert verification.combine_statuses([]) == "UNVERIFIED"
    assert verification.combine_statuses(["PASS", "PASS"]) == "PASS"
    assert verification.combine_statuses(["PASS", "UNVERIFIED"]) == "UNVERIFIED"
    assert verification.combine_statuses(["PASS", "UNVERIFIED", "FAIL"]) == "FAIL"
    assert verification.combine_statuses(["FAIL", "PASS"]) == "FAIL"


def test_standalone_sdf_pass_and_poison_cross_platform(tmp_path: Path):
    """不依赖 proteus_mcp.engine，验证独立 SDF 真实网表诊断的正反例。"""
    good_sdf = tmp_path / "good.SDF"
    good_sdf.write_text(
        "\n".join([
            "ISIS SCHEMATIC DESCRIPTION FORMAT 8.0",
            "*PARTLIST",
            "U1,8086,8086,PROGRAM=demo.com,DBG_MEM_SIZE=0x10000,LOAD_SEG=0x0800",
            "U2,74LS373,74LS373",
            "*NETLIST",
            *[f"AD{i},2\nU1,IO,{16 - i}\nU2,IP,{3 + i}" for i in range(8)],
            "*END",
        ]) + "\n",
        encoding="latin-1",
    )
    good_rep = sim_inspector.inspect_sdf_report(good_sdf)
    assert good_rep.status == "PASS"
    assert good_rep.error_count == 0

    bad_sdf = tmp_path / "bad.SDF"
    bad_sdf.write_text(
        "\n".join([
            "ISIS SCHEMATIC DESCRIPTION FORMAT 8.0",
            "*PARTLIST",
            "U1,8086,8086,PROGRAM=demo.hex,DBG_MEM_SIZE=0x00000,LOAD_SEG=0x0000",
            "U6,8259,8259",
            "*NETLIST",
            "#00000,1",
            "U1,IO,16",
            "#00001,1",
            "U6,IO,11",
            "*END",
        ]) + "\n",
        encoding="latin-1",
    )
    bad_rep = sim_inspector.inspect_sdf_report(bad_sdf)
    assert bad_rep.status == "FAIL"
    rules = {f.rule_id for f in bad_rep.findings}
    assert {"sdf-unconnected-bus-pin", "sdf-8086-no-hex", "sdf-8086-dbg-mem", "sdf-8086-load-seg"} <= rules
