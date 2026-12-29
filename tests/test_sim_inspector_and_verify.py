# -*- coding: utf-8 -*-
"""
Layer 2 (`sim_inspector.py` SDF 真实编译网表) + Layer 3 (动态行为) + 三层交叉校验回归测试（铁律 1 / 2 / 3 / 4）。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import sim_inspector
from proteus_mcp.engine.component_codec import Circuit
from tests.conftest import TRAFFIC_ASM, TRAFFIC_PDS, build_valid_traffic_sdf


# =====================================================================
# 一、Layer 2 SDF 网表正例与毒样本
# =====================================================================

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


def test_poison_sdf_unconnected_8086_and_8259_bus_pins(tmp_path: Path):
    sdf = build_valid_traffic_sdf(tmp_path / "LISA_BROKEN_BUS.SDF")
    text = sdf.read_text(encoding="latin-1")
    # 把 U1 pin 16 (AD0) 和 U6 pin 11 (D0) 从 AD0 网络拆出来孤立成单脚匿名网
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


def test_poison_sdf_stale_mtime_never_passes(tmp_path: Path):
    """防脏缓存测试 1：如果 SDF 修改时间早于 .pdsprj，绝不能报 PASS，必须报 UNVERIFIED。"""
    sdf = build_valid_traffic_sdf(tmp_path / "LISA_STALE.SDF")
    stale_ts = TRAFFIC_PDS.stat().st_mtime - 120.0
    os.utime(sdf, (stale_ts, stale_ts))

    layer = sim_inspector.inspect_sdf_report(sdf, project_path=TRAFFIC_PDS)
    assert layer.status == "UNVERIFIED"
    assert any(s.rule_id == "sdf-freshness" for s in layer.skipped_rules)


def test_poison_sdf_wrong_project_mismatch_fails(tmp_path: Path):
    """防脏缓存测试 2：若读到了另一个工程的残留 SDF（器件表缺失目标工程器件），必须 FAIL。"""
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


def test_auto_discovered_sdf_without_project_is_unverified(tmp_path: Path):
    sdf = build_valid_traffic_sdf(tmp_path / "LISA_AUTO.SDF")
    layer = sim_inspector.inspect_sdf_report(sdf, project_path=None, auto_discovered=True)
    assert layer.status == "UNVERIFIED"
    assert any(s.rule_id == "sdf-project-match" for s in layer.skipped_rules)


# =====================================================================
# 二、Layer 3 动态仿真校验正反例
# =====================================================================

def test_dynamic_layer_assertions_and_frames(tmp_path: Path):
    # 1. 无输入 -> UNVERIFIED
    assert sim_inspector.inspect_dynamic_report().status == "UNVERIFIED"

    # 2. 空断言数组 -> UNVERIFIED（绝不能把 0 断言判 PASS）
    empty_j = tmp_path / "empty.json"
    empty_j.write_text(json.dumps({"source": "mcpbridge", "assertions": []}), encoding="utf-8")
    assert sim_inspector.inspect_dynamic_report(dynamic_json=empty_j).status == "UNVERIFIED"

    # 3. 通过的断言 -> PASS
    ok_j = tmp_path / "ok.json"
    ok_j.write_text(json.dumps({
        "source": "mcpbridge",
        "assertions": [{"name": "ns_green_toggles", "passed": True, "evidence": {"edges": 4}}],
    }), encoding="utf-8")
    assert sim_inspector.inspect_dynamic_report(dynamic_json=ok_j).status == "PASS"

    # 4. 失败的断言 -> FAIL
    bad_j = tmp_path / "bad.json"
    bad_j.write_text(json.dumps({
        "source": "mcpbridge",
        "assertions": [{"name": "ns_green_toggles", "passed": False, "evidence": {"edges": 0}}],
    }), encoding="utf-8")
    bad_rep = sim_inspector.inspect_dynamic_report(dynamic_json=bad_j)
    assert bad_rep.status == "FAIL"
    assert bad_rep.findings[0].rule_id == "dynamic-assertion-failed"

    # 5. 连续帧相同 -> FAIL (dynamic-no-state-change)；连续帧变化 -> PASS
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

def test_three_layer_verify_truth_table(tmp_path: Path, capsys):
    sdf = build_valid_traffic_sdf(tmp_path / "LISA_OK.SDF")
    dyn = tmp_path / "dyn_ok.json"
    dyn.write_text(json.dumps({
        "source": "mcpbridge",
        "assertions": [{"name": "countdown_decrements", "passed": True, "evidence": {"values": [30, 29, 28]}}],
    }), encoding="utf-8")

    # 全三层通过 -> Overall PASS
    full_pass = sim_inspector.verify_project(TRAFFIC_PDS, asm_path=TRAFFIC_ASM, sdf_path=sdf, dynamic_json=dyn)
    assert full_pass.overall_status == "PASS"
    assert full_pass.unverified_layers == []

    # 缺动态层 -> Overall UNVERIFIED（即使静态与 SDF 都 PASS）
    partial = sim_inspector.verify_project(TRAFFIC_PDS, asm_path=TRAFFIC_ASM, sdf_path=sdf)
    assert partial.overall_status == "UNVERIFIED"
    assert partial.unverified_layers == ["dynamic_sim"]

    # 静态有 ERROR（哪怕 SDF 与动态都 PASS）-> Overall FAIL
    c = Circuit.open(str(TRAFFIC_PDS))
    c.set_properties("U1", PROGRAM="bad.hex")
    bad_pds = tmp_path / "bad_static.pdsprj"
    c.save(str(bad_pds), overwrite=True)
    # 刷新 SDF 时间戳使其晚于 bad_pds
    ts = bad_pds.stat().st_mtime + 2.0
    os.utime(sdf, (ts, ts))
    static_fail = sim_inspector.verify_project(bad_pds, asm_path=TRAFFIC_ASM, sdf_path=sdf, dynamic_json=dyn)
    assert static_fail.overall_status == "FAIL"

    # CLI verify --strict --json 验证返回码 0 (PASS) 与 2 (UNVERIFIED)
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
