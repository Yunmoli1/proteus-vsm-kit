# -*- coding: utf-8 -*-
"""
大规模边界、畸形输入（Fuzz）、防误报、Mock Proteus 目录与仿真日志/波形 CSV 回归测试。
"""
from __future__ import annotations

import json
import struct
import zipfile
from pathlib import Path

import pytest

from proteus_vsm_kit import cli, config, netlist_builder, sim_inspector, vsm_advisor
from tests.conftest import ORGAN_PDS, TRAFFIC_ASM, TRAFFIC_PDS, build_valid_traffic_sdf


# =====================================================================
# 一、畸形 / 缺失文件鲁棒性（跨平台纯 Python，绝不抛未捕获异常、绝不误报 PASS）
# =====================================================================

def test_missing_and_corrupt_pdsprj_inputs_fail_cleanly(tmp_path: Path):
    # 1. 不存在的文件
    rep_missing, devs = vsm_advisor.lint_pdsprj_report(tmp_path / "does_not_exist.pdsprj")
    assert rep_missing.status == "FAIL"
    assert devs == []
    assert rep_missing.findings[0].rule_id == "pdsprj-file-readable"
    assert len(rep_missing.skipped_rules) == len(vsm_advisor.STATIC_PDSPRJ_RULES)

    # 2. 非 ZIP 垃圾字节
    garbage = tmp_path / "garbage.pdsprj"
    garbage.write_bytes(b"NOT_A_ZIP_ARCHIVE_AT_ALL_0123456789")
    rep_garbage, _ = vsm_advisor.lint_pdsprj_report(garbage)
    assert rep_garbage.status == "FAIL"
    assert rep_garbage.findings[0].rule_id == "pdsprj-file-readable"

    # 3. 合法 ZIP 但缺 ROOT.DSN
    no_dsn = tmp_path / "no_dsn.pdsprj"
    with zipfile.ZipFile(no_dsn, "w") as z:
        z.writestr("PROJECT.XML", "<PROJECT/>")
    rep_nodsn, _ = vsm_advisor.lint_pdsprj_report(no_dsn)
    assert rep_nodsn.status == "FAIL"
    assert rep_nodsn.findings[0].rule_id == "pdsprj-file-readable"


def test_missing_asm_and_sdf_inputs_fail_cleanly(tmp_path: Path):
    asm_rep = vsm_advisor.lint_asm_report(tmp_path / "missing.asm")
    assert asm_rep.status == "FAIL"
    assert asm_rep.findings[0].rule_id == "asm-file-readable"
    assert len(asm_rep.skipped_rules) == len(vsm_advisor.STATIC_ASM_RULES)

    sdf_missing = sim_inspector.inspect_sdf_report(tmp_path / "missing.SDF")
    assert sdf_missing.status == "FAIL"
    assert sdf_missing.findings[0].rule_id == "sdf-exists-and-readable"

    empty_sdf = tmp_path / "empty.SDF"
    empty_sdf.write_text("; comment only, no partlist or netlist\n", encoding="latin-1")
    sdf_empty = sim_inspector.inspect_sdf_report(empty_sdf)
    assert sdf_empty.status == "FAIL"
    assert sdf_empty.findings[0].rule_id == "sdf-exists-and-readable"


# =====================================================================
# 二、汇编规则防误报与隐蔽正例测试（跨平台纯 Python）
# =====================================================================

def test_asm_false_positive_guardrails_and_tricky_true_positives(tmp_path: Path):
    # 合法 8086 代码：单次移位、CL 移位、注释里的伪指令、方式 0 控制字 0x81 (D7=1) -> 必须 0 误报 PASS
    clean = tmp_path / "clean_guard.asm"
    clean.write_text(
        "\n".join([
            "; ORG 0x0100 (comment must be ignored)",
            "CPU 8086",
            "ORG 0x0000",
            "start:",
            "    ; shr al, 4 (comment must be ignored)",
            "    shr al, 1",
            "    shl ax, 1",
            "    mov cl, 4",
            "    rol bl, cl",
            "    mov dx, PPI_CTL",
            "    mov al, 0x81      ; Mode 0 control word (D7=1, valid)",
            "    out dx, al",
        ]) + "\n",
        encoding="utf-8",
    )
    rep_clean = vsm_advisor.lint_asm_report(clean)
    assert rep_clean.status == "PASS"
    assert rep_clean.findings == []

    # 隐蔽毒样本：ORG 100H、hex 后缀 0086h + 中间夹空行/注释再写 09h、多种 80186 立即数移位
    tricky = tmp_path / "tricky_poison.asm"
    tricky.write_text(
        "\n".join([
            "CPU 8086",
            "ORG 100H",
            "    shl ax, 2",
            "    ror bx, 0x04",
            "    sar dx, 3",
            "    mov dx, 0086h",
            "    ; comment between dx and al",
            "",
            "    mov al, 09h",
            "    out dx, al",
        ]) + "\n",
        encoding="utf-8",
    )
    rep_tricky = vsm_advisor.lint_asm_report(tricky)
    assert rep_tricky.status == "FAIL"
    rules = [f.rule_id for f in rep_tricky.findings]
    assert rules.count("8086-wrong-org") == 1
    assert rules.count("8086-strict-isa") == 3
    assert rules.count("8255-bsr-lockup-bug") == 1


# =====================================================================
# 三、Layer 3 扩展：仿真日志 (--sim-log) 与波形 CSV (--waveform-csv) 测试
# =====================================================================

def test_dynamic_sim_log_pass_warn_fail_and_empty_unverified(tmp_path: Path):
    # 1. 空日志 -> UNVERIFIED（铁律 1：绝不把空日志报 PASS）
    empty_log = tmp_path / "empty.log"
    empty_log.write_text("\n   \n", encoding="utf-8")
    r_empty = sim_inspector.inspect_dynamic_report(sim_log=empty_log)
    assert r_empty.status == "UNVERIFIED"
    assert any(s.rule_id == "dynamic-sim-log" for s in r_empty.skipped_rules)

    # 2. 不存在的日志 -> FAIL
    r_missing = sim_inspector.inspect_dynamic_report(sim_log=tmp_path / "no.log")
    assert r_missing.status == "FAIL"
    assert r_missing.findings[0].rule_id == "dynamic-sim-log-readable"

    # 3. 仅有干净仿真日志（无波形/帧差/断言行为证据）-> UNVERIFIED（铁律 1：日志没报错不代表电路行为正确）
    clean_log = tmp_path / "clean.log"
    clean_log.write_text(
        "VSM Simulation started at 0.000s\nLoaded traffic.com at 0800:0000\nSimulation running normally.\n",
        encoding="utf-8",
    )
    r_clean = sim_inspector.inspect_dynamic_report(sim_log=clean_log)
    assert r_clean.status == "UNVERIFIED"
    assert r_clean.evidence["execution_log_clean"] is True
    assert r_clean.evidence["sim_log"]["error_count"] == 0
    assert any(s.rule_id == "dynamic-behavioral-evidence" for s in r_clean.skipped_rules)

    # 3b. 干净日志 + 真实行为证据（波形跳变）-> PASS
    wave = tmp_path / "ok_wave.csv"
    wave.write_text("TIME,SIG\n0.0,0.0\n0.01,5.0\n0.02,0.0\n", encoding="utf-8")
    r_combo = sim_inspector.inspect_dynamic_report(sim_log=clean_log, waveform_csv=wave)
    assert r_combo.status == "PASS"
    assert r_combo.evidence["execution_log_clean"] is True

    # 4. 仅有含实时性告警的日志（无致命错误，也无行为证据）-> UNVERIFIED 附带 WARNING 与 execution_log_clean=True
    warn_log = tmp_path / "warn.log"
    warn_log.write_text(
        "VSM Simulation started\nSimulation is not running in real time due to excessive CPU load.\n",
        encoding="utf-8",
    )
    r_warn = sim_inspector.inspect_dynamic_report(sim_log=warn_log)
    assert r_warn.status == "UNVERIFIED"
    assert r_warn.evidence["execution_log_clean"] is True
    assert any(f.rule_id == "dynamic-sim-log-warning" and f.severity == "WARNING" for f in r_warn.findings)

    # 5. 含致命错误 -> FAIL
    err_log = tmp_path / "fatal.log"
    err_log.write_text(
        "VSM Simulation started\nFATAL: Cannot open program file 'clock.hex'\n",
        encoding="utf-8",
    )
    r_err = sim_inspector.inspect_dynamic_report(sim_log=err_log)
    assert r_err.status == "FAIL"
    f = next(x for x in r_err.findings if x.rule_id == "dynamic-sim-log-error")
    assert f.evidence["error_samples"][0]["line"] == 2


def test_dynamic_waveform_csv_pass_stuck_and_malformed(tmp_path: Path):
    # 1. 100Hz 方波 CSV（10 个周期 -> 19 次跳变）-> PASS 且估算频率精确
    wave_ok = tmp_path / "square_100hz.csv"
    rows = ["TIME,AUDIO_OUT,LED_NS"]
    for i in range(20):
        t = i * 0.005  # 每 5ms 翻转一次 -> 100Hz
        v = 5.0 if i % 2 == 0 else 0.0
        rows.append(f"{t:.6f},{v:.1f},0.0")
    wave_ok.write_text("\n".join(rows) + "\n", encoding="utf-8")

    r_ok = sim_inspector.inspect_dynamic_report(waveform_csv=wave_ok, min_transitions=5)
    assert r_ok.status == "PASS"
    ch0 = r_ok.evidence["waveform"]["channels"][0]
    assert ch0["channel"] == "AUDIO_OUT"
    assert ch0["transitions"] == 19
    assert 90.0 <= ch0["estimated_hz"] <= 110.0

    # 2. 死锁常电平 CSV -> FAIL (dynamic-waveform-stuck)
    wave_stuck = tmp_path / "stuck.csv"
    wave_stuck.write_text("TIME,OUT0\n0.000,0.0\n0.010,0.0\n0.020,0.0\n", encoding="utf-8")
    r_stuck = sim_inspector.inspect_dynamic_report(waveform_csv=wave_stuck)
    assert r_stuck.status == "FAIL"
    assert r_stuck.findings[0].rule_id == "dynamic-waveform-stuck"

    # 3. 仅表头无数据行 -> FAIL (dynamic-waveform-invalid)
    wave_bad = tmp_path / "header_only.csv"
    wave_bad.write_text("TIME,OUT0\n", encoding="utf-8")
    r_bad = sim_inspector.inspect_dynamic_report(waveform_csv=wave_bad)
    assert r_bad.status == "FAIL"
    assert r_bad.findings[0].rule_id == "dynamic-waveform-invalid"

    # 4. 畸形 JSON 断言文件与单帧目录
    bad_json = tmp_path / "broken.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    r_bjson = sim_inspector.inspect_dynamic_report(dynamic_json=bad_json)
    assert r_bjson.status == "FAIL"
    assert r_bjson.findings[0].rule_id == "dynamic-assertions-readable"

    one_frame_dir = tmp_path / "one_frame"
    one_frame_dir.mkdir()
    (one_frame_dir / "f1.png").write_bytes(b"\x89PNG\r\n\x1a\nONLY_ONE")
    r_one = sim_inspector.inspect_dynamic_report(frames_dir=one_frame_dir)
    assert r_one.status == "UNVERIFIED"


# =====================================================================
# 四、Mock PROTEUS_HOME：测试 config / SAMPLES / HELP 检索路径（跨平台）
# =====================================================================

def test_mock_proteus_home_samples_and_help_search(tmp_path: Path, monkeypatch):
    fake_home = tmp_path / "Proteus 8 Professional"
    (fake_home / "LIBRARY").mkdir(parents=True)
    (fake_home / "HELP").mkdir()
    (fake_home / "SAMPLES" / "8086").mkdir(parents=True)

    (fake_home / "HELP" / "8086.chm").write_bytes(b"ITSF_MOCK_HEADER_8086")
    (fake_home / "HELP" / "misc.chm").write_bytes(b"ITSF_MOCK_LCD1602_INDEX")

    sample_zip = fake_home / "SAMPLES" / "8086" / "mpx_demo.pdsprj"
    with zipfile.ZipFile(sample_zip, "w") as z:
        z.writestr("ROOT.DSN", b"ISIS SCHEMATIC FILE\x1a...7SEG-MPX6-CC...")

    monkeypatch.setenv("PROTEUS_HOME", str(fake_home))
    monkeypatch.delenv("PROTEUS_DATA", raising=False)

    assert config.detect_proteus_home() == fake_home
    assert config.detect_proteus_data(fake_home) == fake_home
    assert config.detect_proteus_help_dir() == fake_home / "HELP"

    s_res = vsm_advisor.search_samples("7SEG-MPX")
    assert s_res["status"] == "PASS"
    assert s_res["count"] == 1
    assert s_res["hits"][0].endswith("mpx_demo.pdsprj")

    h_name = vsm_advisor.search_help("8086")
    assert h_name["status"] == "PASS"
    assert h_name["matches"][0]["match_type"] == "filename"

    h_body = vsm_advisor.search_help("LCD1602")
    assert h_body["status"] == "PASS"
    assert h_body["matches"][0]["file"] == "misc.chm"
    assert h_body["matches"][0]["match_type"] == "embedded_index"

    # 当本机无 Proteus 时，优雅返回 UNVERIFIED 而不是抛异常
    monkeypatch.delenv("PROTEUS_HOME", raising=False)
    monkeypatch.setattr(config, "CANDIDATE_PROTEUS_DIRS", [str(tmp_path / "nonexistent")])
    assert vsm_advisor.search_samples("8086")["status"] == "UNVERIFIED"
    assert vsm_advisor.search_help("8086")["status"] == "UNVERIFIED"


def test_parse_endpoint_and_unknown_cli_subcommand():
    assert netlist_builder.parse_endpoint("U1.AD0") == ("U1", "AD0")
    assert netlist_builder.parse_endpoint(["U4", "PA0"]) == ("U4", "PA0")
    with pytest.raises(ValueError):
        netlist_builder.parse_endpoint("INVALID_ENDPOINT")
    assert cli.main(["nonexistent-subcmd"]) == 2


# =====================================================================
# 五、引擎级边界测试：防误报 + 8259 总线清零 + netlist_builder 负例/双总线
# =====================================================================

@pytest.mark.needs_engine
def test_no_8259_load_seg_zero_no_false_positive_and_bad_mem_str(tmp_path: Path):
    from proteus_mcp.engine.component_codec import Circuit

    # Organ 没有 8259：LOAD_SEG=0x0000 不应误报 8086-load-seg；同时非法 DBG_MEM_SIZE 字符串应稳健命中 8086-dbg-mem
    c = Circuit.open(str(ORGAN_PDS))
    c.set_properties("U1", LOAD_SEG="0x0000", DBG_MEM_SIZE="NOT_A_NUMBER")
    out = tmp_path / "organ_edge.pdsprj"
    c.save(str(out), overwrite=True)

    layer, _ = vsm_advisor.lint_pdsprj_report(out)
    rules = {f.rule_id for f in layer.findings}
    assert "8086-load-seg" not in rules
    assert "8086-dbg-mem" in rules


@pytest.mark.needs_engine
def test_poison_8259_bus_pin_binary_zero(tmp_path: Path):
    from proteus_mcp.engine.component_codec import _entities
    from proteus_mcp.engine.proteus_project import Project

    proj = Project(str(TRAFFIC_PDS))
    entities, _ = _entities(proj._cdb)
    u6 = proj._components["U6"]
    pin_names = [nm for nm, _ in entities["U6"]["pins"]]
    d_idx = pin_names.index("D[0..7]")
    off = u6["xy_offset"] + 25 + 4 * d_idx
    assert struct.unpack_from("<I", proj._dsn, off)[0] > 0
    struct.pack_into("<I", proj._dsn, off, 0)

    bad = tmp_path / "bad_8259_bus.pdsprj"
    proj.save(bad)

    layer, _ = vsm_advisor.lint_pdsprj_report(bad)
    assert layer.status == "FAIL"
    assert any(f.rule_id == "unconnected-bus-pin" and f.target == "U6.D[0..7]" for f in layer.findings)


@pytest.mark.needs_engine
def test_netlist_builder_error_handling_and_dual_bus_build(tmp_path: Path):
    # 1. 非法器件与不存在的引脚 -> 干净返回 FAIL，不崩溃
    bad_spec = tmp_path / "bad_spec.json"
    bad_spec.write_text(json.dumps({
        "name": "Bad Spec",
        "parts": [{"ref": "U1", "device": "NONEXISTENT_CHIP_XYZ", "pos": [0, 0]}],
        "nets": {"SIG": ["U1.NO_PIN"]},
    }), encoding="utf-8")
    ok_bad, payload_bad = netlist_builder.build_from_netlist(bad_spec, tmp_path / "bad_out.pdsprj", donor_project=TRAFFIC_PDS)
    assert ok_bad is False
    assert payload_bad["build_status"] == "FAIL"
    assert len(payload_bad["errors"]) >= 2

    # 2. 双总线声明式建图（同时为 8086.AD[0..15] 与 8259.D[0..7] 生成原生蓝总线）
    dual_spec = tmp_path / "dual_bus.json"
    dual_spec.write_text(json.dumps({
        "name": "Dual Bus 8086+8259",
        "parts": [
            {
                "ref": "U1", "device": "8086", "value": "8086", "pos": [-95.0, 50.0],
                "properties": {
                    "CLOCK": "1MHz", "CLOCK_EXT": "0",
                    "LOAD_SEG": "0x0800", "DBG_MEM_SIZE": "0x10000", "PROGRAM": "dual.com",
                },
            },
            {
                "ref": "U6", "device": "8259", "value": "8259", "pos": [-20.0, 50.0],
                "properties": {"TRACE_GENERAL": "0", "TRACE_COMMANDS": "0"},
            },
            {"ref": "U2", "device": "74LS373", "value": "74LS373", "pos": [55.0, 40.0]},
        ],
        "bus_taps": [
            {"ref": "U1", "pin": "AD[0..15]", "prefix": "AD", "start": 0, "count": 8},
            {"ref": "U6", "pin": "D[0..7]", "prefix": "AD", "start": 0, "count": 8},
        ],
        "nets": {f"AD{i}": [f"U2.D{i}"] for i in range(8)},
        "power": ["U1.MN/$MX$", "U1.READY", "U6.$SP$/$EN$"],
        "ground": ["U1.NMI", "U1.$TEST$", "U1.HOLD/$GT1$", "U2.$OE$"],
    }), encoding="utf-8")
    out_dual = tmp_path / "dual_bus.pdsprj"
    ok_dual, payload_dual = netlist_builder.build_from_netlist(dual_spec, out_dual, donor_project=TRAFFIC_PDS)
    assert ok_dual is True
    ev = payload_dual["audit"]["layers"]["static_pdsprj"]["evidence"]
    assert ev["bus_wire_count"] == 16
    assert ev["junction_count"] == 16
    assert ev["floating_terminal_count"] == 0


@pytest.mark.needs_engine
def test_three_layer_verify_with_sim_log_and_waveform_csv(tmp_path: Path):
    sdf = build_valid_traffic_sdf(tmp_path / "LISA_FULL.SDF")
    log = tmp_path / "sim.log"
    log.write_text("Simulation started.\nRunning 8086 traffic controller.\n", encoding="utf-8")
    wave = tmp_path / "wave.csv"
    wave.write_text("TIME,NS_G\n0.0,0.0\n0.1,5.0\n0.2,0.0\n0.3,5.0\n", encoding="utf-8")

    rep = sim_inspector.verify_project(
        TRAFFIC_PDS,
        asm_path=TRAFFIC_ASM,
        sdf_path=sdf,
        sim_log=log,
        waveform_csv=wave,
    )
    assert rep.overall_status == "PASS"
    assert set(rep.layers["dynamic_sim"].checked_rules) == {"dynamic-sim-log", "dynamic-waveform-csv"}
