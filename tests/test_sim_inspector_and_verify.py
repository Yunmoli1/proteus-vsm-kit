# -*- coding: utf-8 -*-
"""
Layer 2 (`sim_inspector.py` SDF 真实编译网表) + Layer 3 (动态行为) + 三层交叉校验回归测试（铁律 1 / 2 / 3 / 4）。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from proteus_vsm_kit import sim_inspector
from tests.conftest import TRAFFIC_ASM, TRAFFIC_PDS, build_valid_traffic_sdf


# =====================================================================
# 一、Layer 2 SDF 网表正例与毒样本
# =====================================================================

@pytest.mark.needs_engine
def test_sdf_valid_fresh_matching_project_passes(tmp_path: Path):
    sdf = build_valid_traffic_sdf(tmp_path / "LISA_VALID.SDF")
    layer = sim_inspector.inspect_sdf_report(sdf, project_path=TRAFFIC_PDS)
    assert layer.status == "PASS"
    assert layer.error_count == 0
    assert layer.skipped_rules == []
    assert "sdf-freshness" in layer.checked_rules
    assert "sdf-project-match" in layer.checked_rules
    assert len(layer.evidence["bus_pin_connectivity"]["U1"]) == 8
    assert len(layer.evidence["bus_pin_connectivity"]["U6"]) == 8


@pytest.mark.needs_engine
def test_poison_sdf_unconnected_8086_and_8259_bus_pins(tmp_path: Path):
    sdf = build_valid_traffic_sdf(tmp_path / "LISA_BROKEN_BUS.SDF")
    text = sdf.read_text(encoding="latin-1")
    text = text.replace("U1,IO,16\n", "").replace("U6,IO,11\n", "")
    text = text.replace("*END", "#00000,1\nU1,IO,16\n\n#00001,1\nU6,IO,11\n\n*END")
    sdf.write_text(text, encoding="latin-1")
    now = TRAFFIC_PDS.stat().st_mtime + 5.0
    os.utime(sdf, (now, now))

    layer = sim_inspector.inspect_sdf_report(sdf, project_path=TRAFFIC_PDS)
    assert layer.status == "FAIL"
    bus_errs = [f for f in layer.findings if f.rule_id == "sdf-unconnected-bus-pin"]
    targets = {f.target for f in bus_errs}
    assert "U1.AD0(pin 16)" in targets
    assert "U6.D0(pin 11)" in targets


@pytest.mark.needs_engine
def test_poison_sdf_8086_properties(tmp_path: Path):
    sdf = build_valid_traffic_sdf(tmp_path / "LISA_BAD_PROPS.SDF")
    text = sdf.read_text(encoding="latin-1")
    text = text.replace("PROGRAM=traffic.com", "PROGRAM=traffic.hex")
    text = text.replace("DBG_MEM_SIZE=0x10000", "DBG_MEM_SIZE=0x00000")
    text = text.replace("LOAD_SEG=0x0800", "LOAD_SEG=0x0000")
    sdf.write_text(text, encoding="latin-1")
    now = TRAFFIC_PDS.stat().st_mtime + 5.0
    os.utime(sdf, (now, now))

    layer = sim_inspector.inspect_sdf_report(sdf, project_path=TRAFFIC_PDS)
    assert layer.status == "FAIL"
    rules = {f.rule_id for f in layer.findings}
    assert {"sdf-8086-no-hex", "sdf-8086-dbg-mem", "sdf-8086-load-seg"} <= rules


@pytest.mark.needs_engine
def test_poison_sdf_stale_mtime_never_passes(tmp_path: Path):
    sdf = build_valid_traffic_sdf(tmp_path / "LISA_STALE.SDF")
    stale_ts = TRAFFIC_PDS.stat().st_mtime - 120.0
    os.utime(sdf, (stale_ts, stale_ts))

    layer = sim_inspector.inspect_sdf_report(sdf, project_path=TRAFFIC_PDS)
    assert layer.status == "UNVERIFIED"
    assert any(s.rule_id == "sdf-freshness" for s in layer.skipped_rules)


@pytest.mark.needs_engine
def test_poison_sdf_wrong_project_mismatch_fails(tmp_path: Path):
    sdf = tmp_path / "LISA_OTHER_PROJECT.SDF"
    sdf.write_text(
        "ISIS SCHEMATIC DESCRIPTION FORMAT 8.0\n*PARTLIST\nR1,RESISTOR,1k\n*NETLIST\nGND,1\nR1,PS,1\n*END\n",
        encoding="latin-1",
    )
    now = TRAFFIC_PDS.stat().st_mtime + 5.0
    os.utime(sdf, (now, now))

    layer = sim_inspector.inspect_sdf_report(sdf, project_path=TRAFFIC_PDS)
    assert layer.status == "FAIL"
    f = next(x for x in layer.findings if x.rule_id == "sdf-project-match")
    assert "U1" in f.evidence["missing_in_sdf"]


@pytest.mark.needs_engine
def test_poison_sdf_extra_components_fails_project_match(tmp_path: Path):
    """目标工程器件恰好是另一份 SDF 的子集（missing=空但 extra 非空）时，也必须 FAIL 拦截。"""
    sdf = build_valid_traffic_sdf(tmp_path / "LISA_EXTRA.SDF")
    text = sdf.read_text(encoding="latin-1")
    text_extra = text.replace("*PARTLIST\n", "*PARTLIST\nU99,8255A,8255A\n", 1)
    sdf.write_text(text_extra, encoding="latin-1")
    now = TRAFFIC_PDS.stat().st_mtime + 5.0
    os.utime(sdf, (now, now))

    layer = sim_inspector.inspect_sdf_report(sdf, project_path=TRAFFIC_PDS)
    assert layer.status == "FAIL"
    f = next(x for x in layer.findings if x.rule_id == "sdf-project-match")
    assert f.evidence["missing_in_sdf"] == []
    assert f.evidence["extra_in_sdf"] == ["U99"]

    # 合法内部虚拟节点前缀 (#PWR0) 不误报，并显式记录在 ignored_internal_extra 中；但用户下划线前缀 (_U1) 不得跳过
    sdf_internal = tmp_path / "LISA_INTERNAL.SDF"
    sdf_internal.write_text(text.replace("*PARTLIST\n", "*PARTLIST\n#PWR0,POWER,VCC\n", 1), encoding="latin-1")
    os.utime(sdf_internal, (now, now))
    layer_ok = sim_inspector.inspect_sdf_report(sdf_internal, project_path=TRAFFIC_PDS)
    assert layer_ok.status == "PASS"
    assert layer_ok.evidence["project_match"]["ignored_internal_extra"] == ["#PWR0"]

    sdf_underscore = tmp_path / "LISA_UNDERSCORE.SDF"
    sdf_underscore.write_text(text.replace("*PARTLIST\n", "*PARTLIST\n_U1,8255A,8255A\n", 1), encoding="latin-1")
    os.utime(sdf_underscore, (now, now))
    layer_us = sim_inspector.inspect_sdf_report(sdf_underscore, project_path=TRAFFIC_PDS)
    assert layer_us.status == "FAIL"
    f_us = next(x for x in layer_us.findings if x.rule_id == "sdf-project-match")
    assert f_us.evidence["extra_in_sdf"] == ["_U1"]


def test_auto_discovered_sdf_without_project_is_unverified(tmp_path: Path):
    sdf = tmp_path / "LISA_AUTO.SDF"
    sdf.write_text(
        "ISIS SCHEMATIC DESCRIPTION FORMAT 8.0\n*PARTLIST\nU1,8086,8086,PROGRAM=a.com,DBG_MEM_SIZE=0x10000\nU2,74LS373,74LS373\n*NETLIST\n"
        + "\n".join(f"AD{i},2\nU1,IO,{16 - i}\nU2,IP,{3 + i}" for i in range(8))
        + "\n*END\n",
        encoding="latin-1",
    )
    layer = sim_inspector.inspect_sdf_report(sdf, project_path=None, auto_discovered=True)
    assert layer.status == "UNVERIFIED"
    assert any(s.rule_id == "sdf-project-match" for s in layer.skipped_rules)


# =====================================================================
# 二、Layer 3 动态仿真校验正反例（纯 Python，跨平台）
# =====================================================================

def test_dynamic_layer_assertions_and_frames(tmp_path: Path):
    assert sim_inspector.inspect_dynamic_report().status == "UNVERIFIED"

    empty_j = tmp_path / "empty.json"
    empty_j.write_text(json.dumps({"source": "mcpbridge", "assertions": []}), encoding="utf-8")
    assert sim_inspector.inspect_dynamic_report(dynamic_json=empty_j).status == "UNVERIFIED"

    ok_j = tmp_path / "ok.json"
    ok_j.write_text(json.dumps({
        "source": "mcpbridge",
        "assertions": [{"name": "ns_green_toggles", "passed": True, "evidence": {"edges": 4}}],
    }), encoding="utf-8")
    assert sim_inspector.inspect_dynamic_report(dynamic_json=ok_j).status == "PASS"

    bad_j = tmp_path / "bad.json"
    bad_j.write_text(json.dumps({
        "source": "mcpbridge",
        "assertions": [{"name": "ns_green_toggles", "passed": False, "evidence": {"edges": 0}}],
    }), encoding="utf-8")
    bad_rep = sim_inspector.inspect_dynamic_report(dynamic_json=bad_j)
    assert bad_rep.status == "FAIL"
    assert bad_rep.findings[0].rule_id == "dynamic-assertion-failed"

    same_dir = tmp_path / "frames_same"
    same_dir.mkdir()
    (same_dir / "f1.png").write_bytes(b"\x89PNG\r\n\x1a\nIDENTICAL_FRAME")
    (same_dir / "f2.png").write_bytes(b"\x89PNG\r\n\x1a\nIDENTICAL_FRAME")
    same_rep = sim_inspector.inspect_dynamic_report(frames_dir=same_dir)
    assert same_rep.status == "FAIL"
    assert same_rep.findings[0].rule_id == "dynamic-no-state-change"

    diff_dir = tmp_path / "frames_diff"
    diff_dir.mkdir()
    (diff_dir / "f1.png").write_bytes(b"\x89PNG\r\n\x1a\nFRAME_T0")
    (diff_dir / "f2.png").write_bytes(b"\x89PNG\r\n\x1a\nFRAME_T1_UPDATED")
    diff_rep = sim_inspector.inspect_dynamic_report(frames_dir=diff_dir)
    assert diff_rep.status == "PASS"
    assert diff_rep.evidence["frames"]["distinct_frames"] == 2


# =====================================================================
# 三、三层独立交叉校验真值表 (`verify_project` & CLI)
# =====================================================================

@pytest.mark.needs_engine
def test_three_layer_verify_truth_table(tmp_path: Path, capsys):
    from proteus_mcp.engine.component_codec import Circuit

    sdf = build_valid_traffic_sdf(tmp_path / "LISA_OK.SDF")
    dyn = tmp_path / "dyn_ok.json"
    dyn.write_text(json.dumps({
        "source": "mcpbridge",
        "assertions": [{"name": "countdown_decrements", "passed": True, "evidence": {"values": [30, 29, 28]}}],
    }), encoding="utf-8")

    full_pass = sim_inspector.verify_project(TRAFFIC_PDS, asm_path=TRAFFIC_ASM, sdf_path=sdf, dynamic_json=dyn)
    assert full_pass.overall_status == "PASS"
    assert full_pass.unverified_layers == []

    partial = sim_inspector.verify_project(TRAFFIC_PDS, asm_path=TRAFFIC_ASM, sdf_path=sdf)
    assert partial.overall_status == "UNVERIFIED"
    assert partial.unverified_layers == ["dynamic_sim"]

    c = Circuit.open(str(TRAFFIC_PDS))
    c.set_properties("U1", PROGRAM="bad.hex")
    bad_pds = tmp_path / "bad_static.pdsprj"
    c.save(str(bad_pds), overwrite=True)
    ts = bad_pds.stat().st_mtime + 2.0
    os.utime(sdf, (ts, ts))
    static_fail = sim_inspector.verify_project(bad_pds, asm_path=TRAFFIC_ASM, sdf_path=sdf, dynamic_json=dyn)
    assert static_fail.overall_status == "FAIL"

    rc_pass = sim_inspector.main([
        "verify", str(TRAFFIC_PDS),
        "--asm", str(TRAFFIC_ASM),
        "--sdf", str(sdf),
        "--dynamic", str(dyn),
        "--json", "--strict",
    ])
    assert rc_pass == 0
    out_pass = json.loads(capsys.readouterr().out)
    assert out_pass["status"] == "PASS"

    rc_unv = sim_inspector.main([
        "verify", str(TRAFFIC_PDS),
        "--asm", str(TRAFFIC_ASM),
        "--sdf", str(sdf),
        "--json", "--strict",
    ])
    assert rc_unv == 2
    out_unv = json.loads(capsys.readouterr().out)
    assert out_unv["status"] == "UNVERIFIED"
