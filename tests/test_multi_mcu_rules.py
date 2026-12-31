# -*- coding: utf-8 -*-
"""
多芯片生态扩展（8051 / AVR / STM32 / LCD1602）正例 + 毒样本回归测试（铁律 1 / 3 / 4）。

- 纯 Python 测试（知识卡片检索、SDF 属性校验、LCD 忙警告日志）在 Ubuntu 与 Windows 均可直接运行；
- 二进制 `.pdsprj` 正反例测试（`@pytest.mark.needs_engine`）全部使用离线夹具，不依赖本机安装 Proteus。
"""
from __future__ import annotations

from pathlib import Path

import pytest

from proteus_vsm_kit import context_export, sim_inspector, vsm_advisor
from tests.conftest import PASS_DIR

MCU_8051_LCD_PDS = PASS_DIR / "MCU_8051_LCD_CLEAN.pdsprj"
MCU_AVR_PDS = PASS_DIR / "MCU_AVR_CLEAN.pdsprj"
MCU_STM32_PDS = PASS_DIR / "MCU_STM32_CLEAN.pdsprj"


def _rule_ids(layer) -> set[str]:
    return {f.rule_id for f in layer.findings}


def _mutate_project(src: Path, tmp_path: Path, name: str, mutator) -> Path:
    from proteus_mcp.engine.component_codec import Circuit

    c = Circuit.open(str(src))
    mutator(c)
    out = tmp_path / name
    c.save(str(out), overwrite=True)
    return out


# =====================================================================
# 一、跨平台纯 Python 测试（Ubuntu / Windows 通用）
# =====================================================================

def test_all_nine_knowledge_cards_and_no_false_cross_match():
    cards_8051 = vsm_advisor.get_quirks(["AT89C51", "LM016L"])
    assert {c["device"] for c in cards_8051} == {"8051", "LCD1602"}

    cards_avr = vsm_advisor.get_quirks(["ATMEGA328P"])
    assert {c["device"] for c in cards_avr} == {"AVR"}

    cards_stm32 = vsm_advisor.get_quirks(["STM32F103R6"])
    assert {c["device"] for c in cards_stm32} == {"STM32"}

    # 8086 查询不得误匹配 8051
    cards_8086 = vsm_advisor.get_quirks(["8086"])
    assert {c["device"] for c in cards_8086} == {"8086"}


def test_sdf_multi_mcu_avr_and_stm32_pass_and_poison(tmp_path: Path):
    good = tmp_path / "mcu_good.SDF"
    good.write_text(
        "\n".join([
            "ISIS SCHEMATIC DESCRIPTION FORMAT 8.0",
            "*PARTLIST",
            "U1,ATMEGA328P,ATMEGA328P,MODDLL=AVR2.DLL,CLKDIV8=1,PROGRAM=blink.elf",
            "U2,STM32F103R6,STM32F103R6,ITFMOD=CM3STM,PROGRAM=app.elf",
            "*NETLIST",
            "VCC,2,CLASS=POWER",
            "U1,PP,VCC",
            "U2,PP,VDD",
            "*END",
        ]) + "\n",
        encoding="latin-1",
    )
    rep_ok = sim_inspector.inspect_sdf_report(good)
    assert rep_ok.status == "PASS"
    assert rep_ok.error_count == 0
    assert rep_ok.warning_count == 0
    assert {"sdf-avr-clkdiv8-active", "sdf-stm32-no-raw-bin"} <= set(rep_ok.checked_rules)

    bad = tmp_path / "mcu_bad.SDF"
    bad.write_text(
        "\n".join([
            "ISIS SCHEMATIC DESCRIPTION FORMAT 8.0",
            "*PARTLIST",
            "U1,ATMEGA328P,ATMEGA328P,MODDLL=AVR2.DLL,CLKDIV8=0,PROGRAM=blink.hex",
            "U2,STM32F103R6,STM32F103R6,ITFMOD=CM3STM,PROGRAM=raw_flash.bin",
            "*NETLIST",
            "VCC,2,CLASS=POWER",
            "U1,PP,VCC",
            "U2,PP,VDD",
            "*END",
        ]) + "\n",
        encoding="latin-1",
    )
    rep_bad = sim_inspector.inspect_sdf_report(bad)
    assert rep_bad.status == "FAIL"
    rules = _rule_ids(rep_bad)
    assert "sdf-avr-clkdiv8-active" in rules
    assert "sdf-stm32-no-raw-bin" in rules


def test_sim_log_detects_lcd1602_busy_flag_warning(tmp_path: Path):
    log = tmp_path / "lcd_busy.log"
    log.write_text(
        "Simulation started.\n"
        "[LCD1] Controller received data whilst busy.\n"
        "Simulation stopped.\n",
        encoding="utf-8",
    )
    rep = sim_inspector.inspect_dynamic_report(sim_log=log)
    # 仅传仿真日志无行为证据 -> UNVERIFIED，同时标明日志无致命错误并检出 busy 警告
    assert rep.status == "UNVERIFIED"
    assert rep.evidence["execution_log_clean"] is True
    assert rep.warning_count >= 1
    assert any(f.rule_id == "dynamic-sim-log-warning" for f in rep.findings)


def test_romless_8051_helper_and_degraded_multi_mcu_iron_rule_1(tmp_path: Path):
    """验证无片内 ROM 的 80C31 分类护栏，以及 CDB 损坏降级时仍能检出属性类错误且绝不误报 PASS。"""
    import zipfile

    assert vsm_advisor._is_romless_8051("80C31")
    assert not vsm_advisor._is_romless_8051("AT89C51")
    assert not vsm_advisor._is_romless_8051("80C51")

    degraded = tmp_path / "degraded_avr.pdsprj"
    with zipfile.ZipFile(MCU_AVR_PDS, "r") as zin, zipfile.ZipFile(degraded, "w") as zout:
        for info in zin.infolist():
            data = b"CORRUPTED_CDB" if info.filename == "ROOT.CDB" else zin.read(info)
            zout.writestr(info, data)

    layer, devs = vsm_advisor.lint_pdsprj_report(degraded)
    assert layer.status == "UNVERIFIED"
    assert "ATMEGA328P" in devs
    skipped_ids = {s.rule_id for s in layer.skipped_rules}
    assert {"8051-ea-vpp-gnd", "avr-reset-stuck-low", "stm32-boot0-high", "lcd1602-rw-floating"} <= skipped_ids


# =====================================================================
# 二、8051 / LCD1602 / AVR / STM32 正例与毒样本静态规则回归测试
# =====================================================================

@pytest.mark.needs_engine
def test_pass_multi_mcu_clean_fixtures_zero_findings():
    for pds in (MCU_8051_LCD_PDS, MCU_AVR_PDS, MCU_STM32_PDS):
        layer, _ = vsm_advisor.lint_pdsprj_report(pds)
        assert layer.status == "PASS", f"{pds.name} findings: {[f.to_dict() for f in layer.findings]}"
        assert layer.error_count == 0
        assert layer.warning_count == 0
        assert layer.skipped_rules == []
        assert set(vsm_advisor.STATIC_PDSPRJ_RULES) <= set(layer.checked_rules)


@pytest.mark.needs_engine
def test_poison_8051_ea_gnd_and_reset_high_and_p0_open_drain(tmp_path: Path):
    # 1. $EA$ 接 GND（无外扩 ROM -> ERROR）
    def tie_ea_gnd(c):
        ea = next(t for t in c._terminals if t.get("pin") == ("U1", "$EA$"))
        c.delete_terminal(ea["id"])
        c.add_terminal("ground", "", pin=("U1", "$EA$"))

    bad_ea = _mutate_project(MCU_8051_LCD_PDS, tmp_path, "bad_8051_ea.pdsprj", tie_ea_gnd)
    rep_ea, _ = vsm_advisor.lint_pdsprj_report(bad_ea)
    assert rep_ea.status == "FAIL"
    f_ea = next(x for x in rep_ea.findings if x.rule_id == "8051-ea-vpp-gnd")
    assert f_ea.severity == "ERROR"
    assert "GND" in f_ea.evidence["connected_net_names"]

    # 2. RST 直接短接 VCC（高有效复位锁死 -> ERROR）
    def tie_rst_vcc(c):
        rst = next(t for t in c._terminals if t.get("pin") == ("U1", "RST"))
        c.delete_terminal(rst["id"])
        c.add_terminal("power", "VCC", pin=("U1", "RST"))

    bad_rst = _mutate_project(MCU_8051_LCD_PDS, tmp_path, "bad_8051_rst.pdsprj", tie_rst_vcc)
    rep_rst, _ = vsm_advisor.lint_pdsprj_report(bad_rst)
    assert rep_rst.status == "FAIL"
    f_rst = next(x for x in rep_rst.findings if x.rule_id == "8051-reset-stuck-high")
    assert f_rst.severity == "ERROR"
    assert "VCC" in f_rst.evidence["connected_net_names"]

    # 3. 移除上拉排阻 RP1 -> 命中 8051-p0-open-drain (WARNING)
    bad_p0 = _mutate_project(MCU_8051_LCD_PDS, tmp_path, "bad_8051_p0.pdsprj", lambda c: c.delete_component("RP1"))
    rep_p0, _ = vsm_advisor.lint_pdsprj_report(bad_p0)
    f_p0 = next(x for x in rep_p0.findings if x.rule_id == "8051-p0-open-drain")
    assert f_p0.severity == "WARNING"
    assert len(f_p0.evidence["unpulled_p0_pins"]) == 4


@pytest.mark.needs_engine
def test_poison_lcd1602_rw_ctrl_databus_and_vee(tmp_path: Path):
    # 1. RW 悬空 -> ERROR
    def float_rw(c):
        t = next(t for t in c._terminals if t.get("pin") == ("LCD1", "RW"))
        c.delete_terminal(t["id"])

    bad_rw = _mutate_project(MCU_8051_LCD_PDS, tmp_path, "bad_lcd_rw.pdsprj", float_rw)
    rep_rw, _ = vsm_advisor.lint_pdsprj_report(bad_rw)
    assert rep_rw.status == "FAIL"
    assert "lcd1602-rw-floating" in _rule_ids(rep_rw)

    # 2. E 控制脚未接 -> ERROR
    def unhook_e(c):
        t = next(t for t in c._terminals if t.get("pin") == ("LCD1", "E"))
        c.delete_terminal(t["id"])

    bad_e = _mutate_project(MCU_8051_LCD_PDS, tmp_path, "bad_lcd_e.pdsprj", unhook_e)
    rep_e, _ = vsm_advisor.lint_pdsprj_report(bad_e)
    assert rep_e.status == "FAIL"
    f_e = next(x for x in rep_e.findings if x.rule_id == "lcd1602-control-unconnected")
    assert "E" in f_e.evidence["missing_control_pins"]

    # 3. 4 位模式误接 D0~D3 而未接 D4~D7 -> ERROR
    def wrong_lower_nibble(c):
        for bit in (4, 5, 6, 7):
            t = next(t for t in c._terminals if t.get("pin") == ("LCD1", f"D{bit}"))
            c.delete_terminal(t["id"])
        for bit in (0, 1, 2, 3):
            c.add_terminal("label", f"LCD_D{bit + 4}", pin=("LCD1", f"D{bit}"))

    bad_bus = _mutate_project(MCU_8051_LCD_PDS, tmp_path, "bad_lcd_nibble.pdsprj", wrong_lower_nibble)
    rep_bus, _ = vsm_advisor.lint_pdsprj_report(bad_bus)
    assert rep_bus.status == "FAIL"
    f_bus = next(x for x in rep_bus.findings if x.rule_id == "lcd1602-data-bus-invalid")
    assert f_bus.evidence["connected_data_pins"] == ["D0", "D1", "D2", "D3"]
    assert f_bus.evidence["missing_upper_nibble"] == ["D4", "D5", "D6", "D7"]

    # 4. VEE 直接短接 VCC -> WARNING
    def short_vee_vcc(c):
        t = next(t for t in c._terminals if t.get("pin") == ("LCD1", "VEE"))
        c.delete_terminal(t["id"])
        c.add_terminal("power", "VCC", pin=("LCD1", "VEE"))

    bad_vee = _mutate_project(MCU_8051_LCD_PDS, tmp_path, "bad_lcd_vee.pdsprj", short_vee_vcc)
    rep_vee, _ = vsm_advisor.lint_pdsprj_report(bad_vee)
    f_vee = next(x for x in rep_vee.findings if x.rule_id == "lcd1602-vee-shorted-vdd")
    assert f_vee.severity == "WARNING"
    assert "VCC" in f_vee.evidence["connected_net_names"]


@pytest.mark.needs_engine
def test_poison_avr_clkdiv8_wdton_and_reset_low(tmp_path: Path):
    # 1. CLKDIV8=0 + WDTON=0 -> 双 WARNING
    bad_fuse = _mutate_project(
        MCU_AVR_PDS,
        tmp_path,
        "bad_avr_fuses.pdsprj",
        lambda c: c.set_properties("U1", CLKDIV8="0", WDTON="0"),
    )
    rep_fuse, _ = vsm_advisor.lint_pdsprj_report(bad_fuse)
    assert {"avr-clkdiv8-active", "avr-wdton-active"} <= _rule_ids(rep_fuse)
    assert rep_fuse.error_count == 0
    assert rep_fuse.warning_count >= 2

    # 2. RESET 直连 GND -> ERROR
    def tie_reset_gnd(c):
        t = next(t for t in c._terminals if t.get("pin") == ("U1", "PC6/$RESET$/PCINT14"))
        c.delete_terminal(t["id"])
        c.add_terminal("ground", "", pin=("U1", "PC6/$RESET$/PCINT14"))

    bad_rst = _mutate_project(MCU_AVR_PDS, tmp_path, "bad_avr_rst.pdsprj", tie_reset_gnd)
    rep_rst, _ = vsm_advisor.lint_pdsprj_report(bad_rst)
    assert rep_rst.status == "FAIL"
    f_rst = next(x for x in rep_rst.findings if x.rule_id == "avr-reset-stuck-low")
    assert "GND" in f_rst.evidence["connected_net_names"]


@pytest.mark.needs_engine
def test_poison_stm32_raw_bin_boot0_high_and_nrst_low(tmp_path: Path):
    # 1. PROGRAM=firmware.bin -> ERROR
    bad_bin = _mutate_project(
        MCU_STM32_PDS,
        tmp_path,
        "bad_stm32_bin.pdsprj",
        lambda c: c.set_properties("U1", PROGRAM="firmware.bin"),
    )
    rep_bin, _ = vsm_advisor.lint_pdsprj_report(bad_bin)
    assert rep_bin.status == "FAIL"
    f_bin = next(x for x in rep_bin.findings if x.rule_id == "stm32-no-raw-bin")
    assert f_bin.evidence["actual"] == "firmware.bin"

    # 2. BOOT0 接 VDD -> ERROR
    def tie_boot0_vdd(c):
        t = next(t for t in c._terminals if t.get("pin") == ("U1", "BOOT0"))
        c.delete_terminal(t["id"])
        c.add_terminal("power", "VDD", pin=("U1", "BOOT0"))

    bad_b0 = _mutate_project(MCU_STM32_PDS, tmp_path, "bad_stm32_boot0.pdsprj", tie_boot0_vdd)
    rep_b0, _ = vsm_advisor.lint_pdsprj_report(bad_b0)
    assert rep_b0.status == "FAIL"
    f_b0 = next(x for x in rep_b0.findings if x.rule_id == "stm32-boot0-high")
    assert "VDD" in f_b0.evidence["connected_net_names"]

    # 3. NRST 接 GND -> ERROR
    def tie_nrst_gnd(c):
        t = next(t for t in c._terminals if t.get("pin") == ("U1", "NRST"))
        c.delete_terminal(t["id"])
        c.add_terminal("ground", "", pin=("U1", "NRST"))

    bad_nrst = _mutate_project(MCU_STM32_PDS, tmp_path, "bad_stm32_nrst.pdsprj", tie_nrst_gnd)
    rep_nrst, _ = vsm_advisor.lint_pdsprj_report(bad_nrst)
    assert rep_nrst.status == "FAIL"
    f_nrst = next(x for x in rep_nrst.findings if x.rule_id == "stm32-nrst-stuck-low")
    assert "GND" in f_nrst.evidence["connected_net_names"]


@pytest.mark.needs_engine
def test_context_export_multi_mcu_surfaces_fuses_and_quirks():
    ctx_8051 = context_export.export_context(MCU_8051_LCD_PDS)
    assert ctx_8051["snapshot_status"] == "PASS"
    assert {q["device"] for q in ctx_8051["matched_quirks"]} == {"8051", "LCD1602"}

    ctx_avr = context_export.export_context(MCU_AVR_PDS)
    assert ctx_avr["snapshot_status"] == "PASS"
    assert {q["device"] for q in ctx_avr["matched_quirks"]} == {"AVR"}
    u1_avr = next(c for c in ctx_avr["components"] if c["ref"] == "U1")
    assert u1_avr["properties"]["CLKDIV8"] == "1"
    assert u1_avr["properties"]["WDTON"] == "1"

    ctx_stm = context_export.export_context(MCU_STM32_PDS)
    assert ctx_stm["snapshot_status"] == "PASS"
    assert {q["device"] for q in ctx_stm["matched_quirks"]} == {"STM32"}
    u1_stm = next(c for c in ctx_stm["components"] if c["ref"] == "U1")
    assert u1_stm["properties"]["PROGRAM"] == "blink.elf"
