# -*- coding: utf-8 -*-
"""
B 线静态审计器 (`vsm_advisor.py`) 正例 + 毒样本（负例）双向回归测试（铁律 1 / 3 / 4）。

覆盖全部 15 条 `.pdsprj` 静态规则 + 4 条 `.asm` 汇编规则 + 降级/损坏防假阴性 + CLI JSON 契约。
"""
from __future__ import annotations

import json
import struct
import zipfile
from pathlib import Path

import pytest

import vsm_advisor
from config import BASE_TEMPLATE
from proteus_mcp.engine.component_codec import Circuit, _entities
from proteus_mcp.engine.proteus_project import Project
from tests.conftest import (
    CLOCK_ASM,
    CLOCK_PDS,
    ORGAN_ASM,
    ORGAN_PDS,
    TRAFFIC_ASM,
    TRAFFIC_PDS,
)


def _rule_ids(report) -> set[str]:
    return {f.rule_id for f in report.findings}


def _save_mutated_traffic(tmp_path: Path, name: str, mutator) -> Path:
    c = Circuit.open(str(TRAFFIC_PDS))
    mutator(c)
    out = tmp_path / name
    c.save(str(out), overwrite=True)
    return out


# =====================================================================
# 一、正例回归测试（Pass Fixtures）
# =====================================================================

def test_pass_traffic_clean_static_pass_overall_unverified():
    rep = vsm_advisor.audit_static(TRAFFIC_PDS, TRAFFIC_ASM)
    data = rep.to_dict()

    assert data["layers"]["static_pdsprj"]["status"] == "PASS"
    assert data["layers"]["static_pdsprj"]["error_count"] == 0
    assert data["layers"]["static_pdsprj"]["warning_count"] == 0
    assert data["layers"]["static_pdsprj"]["skipped_rules"] == []
    assert set(vsm_advisor.STATIC_PDSPRJ_RULES) <= set(data["layers"]["static_pdsprj"]["checked_rules"])

    assert data["layers"]["static_asm"]["status"] == "PASS"
    assert data["layers"]["static_asm"]["error_count"] == 0

    assert data["static_status"] == "PASS"
    # 铁律 1：仅运行静态检查时，未验证网表和动态层，overall 绝不能是 PASS
    assert data["status"] == "UNVERIFIED"
    assert set(data["unverified_layers"]) == {"netlist_sdf", "dynamic_sim"}

    # 铁律 4：总线引脚真实非零 wire_offset 证据必须可复核
    bus_pins = data["layers"]["static_pdsprj"]["evidence"]["bus_pins"]
    assert any(bp["ref"] == "U1" and bp["pin"] == "AD[0..15]" and bp["wire_offset"] > 0 for bp in bus_pins)
    assert any(bp["ref"] == "U6" and bp["pin"] == "D[0..7]" and bp["wire_offset"] > 0 for bp in bus_pins)


def test_pass_organ_clean_static_pass():
    rep = vsm_advisor.audit_static(ORGAN_PDS, ORGAN_ASM)
    data = rep.to_dict()
    assert data["layers"]["static_pdsprj"]["status"] == "PASS"
    assert data["layers"]["static_pdsprj"]["error_count"] == 0
    assert data["layers"]["static_asm"]["status"] == "PASS"
    assert data["static_status"] == "PASS"
    assert data["status"] == "UNVERIFIED"


def test_clock_clean_gui_saved_honestly_reports_unverified_not_pass():
    """Clock_CLEAN 含有 2 个手动 GUI 残留的 0x01 孤立节点，绝不能伪报 PASS；同时仍需执行其余 14 条规则。"""
    rep = vsm_advisor.audit_static(CLOCK_PDS, CLOCK_ASM)
    pds = rep.layers["static_pdsprj"]

    # 铁律 1：绝不能报 PASS
    assert pds.status == "UNVERIFIED"
    assert any(s.rule_id == "pdsprj-graph-completeness" for s in pds.skipped_rules)
    assert len(pds.evidence["unknown_ranges"]) == 2
    assert pds.evidence["unknown_ranges"][0]["suspected_kind"] == "orphaned_or_endpoint_junction_0x01"

    # 其余 14 条规则照常执行：大小写 C1/c1 正确合并故无 uln2003 误报，同时如实检出 K1 STATE=1 警告
    assert "uln2003-open-collector-ghosting" in pds.checked_rules
    assert "uln2003-open-collector-ghosting" not in _rule_ids(pds)
    assert "button-locked-state1" in _rule_ids(pds)
    assert rep.layers["static_asm"].status == "PASS"


# =====================================================================
# 二、.pdsprj 每条规则的毒样本测试（Poison Fixtures）
# =====================================================================

def test_poison_8086_no_hex(tmp_path: Path):
    bad = _save_mutated_traffic(tmp_path, "bad_hex.pdsprj", lambda c: c.set_properties("U1", PROGRAM="firmware.hex"))
    layer, _ = vsm_advisor.lint_pdsprj_report(bad)
    assert layer.status == "FAIL"
    f = next(x for x in layer.findings if x.rule_id == "8086-no-hex")
    assert f.severity == "ERROR"
    assert f.evidence["actual"] == "firmware.hex"


def test_poison_8086_dbg_mem_zero(tmp_path: Path):
    bad = _save_mutated_traffic(tmp_path, "bad_mem.pdsprj", lambda c: c.set_properties("U1", DBG_MEM_SIZE="0x00000"))
    layer, _ = vsm_advisor.lint_pdsprj_report(bad)
    assert layer.status == "FAIL"
    f = next(x for x in layer.findings if x.rule_id == "8086-dbg-mem")
    assert f.severity == "ERROR"
    assert f.evidence["parsed_int"] == 0


def test_poison_8086_load_seg_zero_with_8259(tmp_path: Path):
    bad = _save_mutated_traffic(tmp_path, "bad_seg.pdsprj", lambda c: c.set_properties("U1", LOAD_SEG="0x0000"))
    layer, _ = vsm_advisor.lint_pdsprj_report(bad)
    assert layer.status == "FAIL"
    f = next(x for x in layer.findings if x.rule_id == "8086-load-seg")
    assert f.severity == "ERROR"
    assert f.evidence["has_8259"] is True


def test_poison_8086_cheat_reset_cap(tmp_path: Path):
    def add_reset_cap(c: Circuit):
        c.import_device("CAPACITOR", donor_project=str(CLOCK_PDS))
        c.add("CAPACITOR", "C99", "10u", -11000000, -1500000)
        c.add_terminal("label", "RESET", pin=("C99", "1"))
        c.add_terminal("power", "VCC", pin=("C99", "2"))

    bad = _save_mutated_traffic(tmp_path, "bad_reset_cap.pdsprj", add_reset_cap)
    layer, _ = vsm_advisor.lint_pdsprj_report(bad)
    f = next(x for x in layer.findings if x.rule_id == "8086-cheat-reset-cap")
    assert f.severity == "WARNING"
    assert f.evidence["capacitor_ref"] == "C99"


def test_poison_8259_sp_en_gnd(tmp_path: Path):
    def tie_sp_to_gnd(c: Circuit):
        sp_term = next(t for t in c._terminals if t.get("pin") == ("U6", "$SP$/$EN$"))
        c.delete_terminal(sp_term["id"])
        c.add_terminal("ground", "", pin=("U6", "$SP$/$EN$"))

    bad = _save_mutated_traffic(tmp_path, "bad_8259_sp.pdsprj", tie_sp_to_gnd)
    layer, _ = vsm_advisor.lint_pdsprj_report(bad)
    assert layer.status == "FAIL"
    f = next(x for x in layer.findings if x.rule_id == "8259-sp-en-vcc")
    assert f.severity == "ERROR"
    assert "GND" in f.evidence["connected_net_names"]


def test_poison_8259_trace_lag(tmp_path: Path):
    bad = _save_mutated_traffic(
        tmp_path,
        "bad_8259_trace.pdsprj",
        lambda c: c.set_properties("U6", TRACE_GENERAL="3", TRACE_COMMANDS="3"),
    )
    layer, _ = vsm_advisor.lint_pdsprj_report(bad)
    f = next(x for x in layer.findings if x.rule_id == "8259-trace-lag")
    assert f.severity == "WARNING"
    assert f.evidence["TRACE_GENERAL"] == "3"


def test_poison_button_locked_state1(tmp_path: Path):
    bad = _save_mutated_traffic(tmp_path, "bad_btn.pdsprj", lambda c: c.set_properties("K1", STATE="1"))
    layer, _ = vsm_advisor.lint_pdsprj_report(bad)
    f = next(x for x in layer.findings if x.rule_id == "button-locked-state1")
    assert f.severity == "WARNING"
    assert f.target == "K1"


def test_poison_uln2003_missing_pullup(tmp_path: Path):
    bad = _save_mutated_traffic(tmp_path, "bad_uln_no_rp1.pdsprj", lambda c: c.delete_component("RP1"))
    layer, _ = vsm_advisor.lint_pdsprj_report(bad)
    assert layer.status == "FAIL"
    f = next(x for x in layer.findings if x.rule_id == "uln2003-open-collector-ghosting")
    assert f.severity == "ERROR"
    assert f.evidence["display_ref"] == "U8"
    assert len(f.evidence["unpulled_digits"]) == 2


def test_poison_unconnected_bus_pin_binary_zero(tmp_path: Path):
    """直接清零 U1.AD[0..15] 的二进制 wire_offset，验证静态审计器硬拦截。"""
    proj = Project(str(TRAFFIC_PDS))
    entities, _ = _entities(proj._cdb)
    u1 = proj._components["U1"]
    pin_names = [nm for nm, _ in entities["U1"]["pins"]]
    ad_idx = pin_names.index("AD[0..15]")
    off = u1["xy_offset"] + 25 + 4 * ad_idx
    assert struct.unpack_from("<I", proj._dsn, off)[0] > 0
    struct.pack_into("<I", proj._dsn, off, 0)

    bad = tmp_path / "bad_bus_disconnected.pdsprj"
    proj.save(bad)

    layer, _ = vsm_advisor.lint_pdsprj_report(bad)
    assert layer.status == "FAIL"
    f = next(x for x in layer.findings if x.rule_id == "unconnected-bus-pin")
    assert f.target == "U1.AD[0..15]"
    assert f.evidence["wire_offset"] == 0


def test_poison_floating_terminal(tmp_path: Path):
    bad = _save_mutated_traffic(
        tmp_path,
        "bad_floating.pdsprj",
        lambda c: c.add_terminal("label", "ORPHAN_SIG", position=(0, 0)),
    )
    layer, _ = vsm_advisor.lint_pdsprj_report(bad)
    assert layer.status == "FAIL"
    f = next(x for x in layer.findings if x.rule_id == "floating-terminal")
    assert f.evidence["count"] >= 1
    assert any(t["name"] == "ORPHAN_SIG" and t["wire_offset"] == 0 for t in f.evidence["terminals"])


def test_poison_layout_oob_terminal(tmp_path: Path):
    def place_oob(c: Circuit):
        c.add("RESISTOR", "R99", "1k", 12500000, 0)
        c.add_terminal("label", "EDGE_SIG", pin=("R99", "2"))

    bad = _save_mutated_traffic(tmp_path, "bad_oob.pdsprj", place_oob)
    layer, _ = vsm_advisor.lint_pdsprj_report(bad)
    f = next(x for x in layer.findings if x.rule_id == "layout-oob-terminal")
    assert any(t["name"] == "EDGE_SIG" for t in f.evidence["terminals"])


def test_poison_layout_wire_terminal_collision_and_symbol_and_label_overlap(tmp_path: Path):
    """构造最小器件电路，刻意制造导线穿异器件终端、标签重叠与符号近距碰撞。"""
    U = 100000
    c = Circuit(template_project=str(BASE_TEMPLATE))
    c.import_device("RESISTOR", donor_project=str(TRAFFIC_PDS))
    c.add("RESISTOR", "R1", "1k", 0, 0)
    c.add("RESISTOR", "R2", "1k", int(2.54 * U), int(1.0 * U))
    c.add("RESISTOR", "R3", "1k", int(25.4 * U), 0)
    c.add_terminal("label", "LONG_LABEL_A", pin=("R1", "1"))
    c.add_terminal("label", "LONG_LABEL_B", pin=("R2", "1"))
    # 放 R4 在下方，并用合法正交导线连接 R3.2(+x 出口) 与 R4.1(-x 出口)，使导线穿过 R2.1 左侧终端符号中心
    r2_pin1 = next(p for p in c.pins("R2") if p["name"] == "1")["position"]
    tx = r2_pin1[0] - int(7.62 * U)
    c.add("RESISTOR", "R4", "1k", tx + int(5.08 * U), r2_pin1[1] - int(15.24 * U))
    r3_p2 = next(p for p in c.pins("R3") if p["name"] == "2")["position"]
    r4_p1 = next(p for p in c.pins("R4") if p["name"] == "1")["position"]
    c.connect(
        ("R3", "2"),
        ("R4", "1"),
        points=[
            r3_p2,
            (r3_p2[0] + int(2.54 * U), r3_p2[1]),
            (r3_p2[0] + int(2.54 * U), r2_pin1[1] + int(10.16 * U)),
            (tx, r2_pin1[1] + int(10.16 * U)),
            (tx, r4_p1[1]),
            r4_p1,
        ],
    )

    out = tmp_path / "bad_geometry.pdsprj"
    c.save(str(out), overwrite=True)

    layer, _ = vsm_advisor.lint_pdsprj_report(out)
    hit_rules = _rule_ids(layer)
    assert "layout-terminal-symbol-collision" in hit_rules
    assert "layout-label-overlap" in hit_rules
    assert "layout-wire-terminal-collision" in hit_rules


# =====================================================================
# 三、.asm 汇编规则毒样本测试
# =====================================================================

def test_poison_asm_all_rules(tmp_path: Path):
    import re
    base = TRAFFIC_ASM.read_text(encoding="utf-8")

    # 1. 缺 CPU 8086
    no_cpu = tmp_path / "no_cpu.asm"
    no_cpu.write_text(re.sub(r"(?im)^\s*CPU\s+8086\b", "; CPU omitted", base), encoding="utf-8")
    rep1 = vsm_advisor.lint_asm_report(no_cpu)
    assert "8086-missing-cpu-directive" in _rule_ids(rep1)

    # 2. 错误 ORG 0x0100
    bad_org = tmp_path / "bad_org.asm"
    bad_org.write_text("CPU 8086\nORG 0x0100\nstart: nop\n", encoding="utf-8")
    rep2 = vsm_advisor.lint_asm_report(bad_org)
    assert rep2.status == "FAIL"
    f_org = next(x for x in rep2.findings if x.rule_id == "8086-wrong-org")
    assert f_org.evidence["line"] == 2

    # 3. 80186 立即数移位指令
    bad_isa = tmp_path / "bad_isa.asm"
    bad_isa.write_text("CPU 8086\nORG 0x0000\n    shr al, 4\n", encoding="utf-8")
    rep3 = vsm_advisor.lint_asm_report(bad_isa)
    assert rep3.status == "FAIL"
    f_isa = next(x for x in rep3.findings if x.rule_id == "8086-strict-isa")
    assert f_isa.evidence["immediate"] == 4
    assert f_isa.evidence["line"] == 3

    # 4. 8255A BSR 锁死 Bug
    bad_bsr = tmp_path / "bad_bsr.asm"
    bad_bsr.write_text("CPU 8086\nORG 0x0000\n    mov dx, PPI_CTL\n    mov al, 0x08\n    out dx, al\n", encoding="utf-8")
    rep4 = vsm_advisor.lint_asm_report(bad_bsr)
    assert rep4.status == "FAIL"
    f_bsr = next(x for x in rep4.findings if x.rule_id == "8255-bsr-lockup-bug")
    assert f_bsr.evidence["value_hex"] == "0x08"


# =====================================================================
# 四、铁律 1 专项防假阴性测试（损坏/降级绝不报 PASS）+ CLI JSON 契约
# =====================================================================

def test_iron_rule_1_degraded_parse_never_returns_pass(tmp_path: Path):
    """破坏 ROOT.CDB 迫使静态审计降级到 raw DSN 解析，断言绝不能输出 PASS 且 skipped_rules 非空。"""
    degraded = tmp_path / "corrupt_cdb.pdsprj"
    with zipfile.ZipFile(TRAFFIC_PDS, "r") as zin, zipfile.ZipFile(degraded, "w") as zout:
        for info in zin.infolist():
            data = b"CORRUPTED_CDB_HEADER" if info.filename == "ROOT.CDB" else zin.read(info)
            zout.writestr(info, data)

    layer, _ = vsm_advisor.lint_pdsprj_report(degraded)
    assert layer.status != "PASS"
    assert layer.status == "UNVERIFIED"
    skipped_ids = {s.rule_id for s in layer.skipped_rules}
    assert {"pdsprj-graph-completeness", "unconnected-bus-pin", "floating-terminal", "uln2003-open-collector-ghosting"} <= skipped_ids


def test_cli_json_and_strict_exit_codes(capsys):
    # Traffic: static PASS -> --strict returns 0
    rc_traffic = vsm_advisor.main(["lint", str(TRAFFIC_PDS), str(TRAFFIC_ASM), "--json", "--strict"])
    assert rc_traffic == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == "1.0.0"
    assert payload["static_status"] == "PASS"
    assert payload["status"] == "UNVERIFIED"

    # Clock: static UNVERIFIED -> --strict returns 2
    rc_clock = vsm_advisor.main(["lint", str(CLOCK_PDS), str(CLOCK_ASM), "--json", "--strict"])
    assert rc_clock == 2
    payload_clock = json.loads(capsys.readouterr().out)
    assert payload_clock["static_status"] == "UNVERIFIED"
    assert len(payload_clock["skipped_rules"]) >= 3
