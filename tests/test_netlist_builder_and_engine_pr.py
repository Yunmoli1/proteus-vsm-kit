# -*- coding: utf-8 -*-
"""
声明式网表建图 (`netlist_builder.py`) + A 线底层引擎 PR #1 (Proteus 8.6) & PR #2 (原生 BUS WIRE) 离线单元测试。
"""
from __future__ import annotations

import struct
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from proteus_vsm_kit import netlist_builder
from proteus_vsm_kit.config import BASE_TEMPLATE, REPO_ROOT
from tests.conftest import ORGAN_PDS, TRAFFIC_PDS

pytestmark = pytest.mark.needs_engine


# =====================================================================
# 一、B 线声明式网表原生蓝总线建图测试
# =====================================================================

def test_netlist_builder_offline_native_bus_taps_passes_audit(tmp_path: Path):
    from proteus_mcp.engine.component_codec import Circuit

    spec = REPO_ROOT / "examples" / "netlist_demo.json"
    out = tmp_path / "netlist_demo_out.pdsprj"

    ok, payload = netlist_builder.build_from_netlist(spec, out, donor_project=TRAFFIC_PDS, as_json=False)
    assert ok is True
    assert payload["build_status"] == "PASS"
    assert payload["geometry"]["overlaps"] == []
    assert payload["geometry"]["oob"] == []
    assert payload["geometry"]["near_terminals"] == []

    pds_layer = payload["audit"]["layers"]["static_pdsprj"]
    assert pds_layer["status"] == "PASS"
    assert pds_layer["error_count"] == 0
    assert pds_layer["warning_count"] == 0
    assert pds_layer["evidence"]["bus_wire_count"] == 8
    assert pds_layer["evidence"]["floating_terminal_count"] == 0

    reopened = Circuit.open(str(out))
    assert len(reopened._parts) == 7


# =====================================================================
# 二、A 线 PR #1 单元测试：Proteus 8.6 (FILEVER 814 / CDB v5 / $MKRBUSNODE)
# =====================================================================

def test_a_line_pr1_proteus_86_filever_814_and_cdb_v5_parse():
    from proteus_mcp.engine.component_codec import _entities
    from proteus_mcp.engine.proteus_project import Project

    for path in (BASE_TEMPLATE, ORGAN_PDS, TRAFFIC_PDS):
        proj = Project(str(path))
        meta = ET.fromstring(proj._members["PROJECT.XML"])
        assert meta.find("TIMESTAMP").get("FILEVER") == "814"
        cdb_ver = struct.unpack_from("<I", proj._cdb, 0)[0]
        assert cdb_ver == 5
        entities, bridge = _entities(proj._cdb)
        assert len(bridge) == 12
        assert bridge == struct.pack("<3I", 1, 1, 1)
        assert len(entities) == len(proj._components)


def test_a_line_pr1_mkrbusnode_pin_geometry_resolution():
    from proteus_mcp.engine.pin_geometry import symbol_pins
    from proteus_mcp.engine.proteus_project import Project

    proj = Project(str(TRAFFIC_PDS))
    pins_8086 = {p["name"]: p for p in symbol_pins(proj._dsn, "8086")}
    assert "AD[0..15]" in pins_8086
    assert pins_8086["AD[0..15]"]["tip"] != pins_8086["AD[0..15]"]["anchor"]

    pins_8259 = {p["name"]: p for p in symbol_pins(proj._dsn, "8259")}
    assert "D[0..7]" in pins_8259
    assert pins_8259["D[0..7]"]["tip"] != pins_8259["D[0..7]"]["anchor"]


# =====================================================================
# 三、A 线 PR #2 单元测试：原生 BUS WIRE + 0x01 Junction + Circuit.add_bus_taps
# =====================================================================

def test_a_line_pr2_native_bus_wire_and_add_bus_taps_roundtrip(tmp_path: Path):
    from proteus_mcp.engine.component_codec import Circuit, _entities
    from proteus_mcp.engine.net_objects import decode_net_objects
    from proteus_mcp.engine.proteus_project import Project

    U = 100000
    c = Circuit(template_project=str(BASE_TEMPLATE))
    c.add("8086", "U1", "8086", -80 * U, 40 * U, properties={
        "CLOCK": "1MHz",
        "CLOCK_EXT": "0",
        "LOAD_SEG": "0x0800",
        "DBG_MEM_SIZE": "0x10000",
        "PROGRAM": "test.com",
    })
    c.add("74LS373", "U2", "74LS373", -10 * U, 30 * U)

    ad_pin = next(p for p in c.pins("U1") if p["name"] == "AD[0..15]")
    bx, by = ad_pin["position"]
    start_x = int(round((bx / U + 5.08) / 2.54) * 2.54 * U)
    taps = [
        (f"AD{i}", (start_x + int(round(i * 2.54 * U)), by + int(round((7.62 if i % 2 == 0 else 12.70) * U))), 270)
        for i in range(8)
    ]
    ids = c.add_bus_taps(("U1", "AD[0..15]"), "AD[0..15]", taps)
    assert len(ids) == 8

    for i in range(8):
        c.add_terminal("label", f"AD{i}", pin=("U2", f"D{i}"))

    out1 = tmp_path / "bus_roundtrip_1.pdsprj"
    c.save(str(out1), overwrite=True)

    proj1 = Project(str(out1))
    assert b"BUS WIRE\x00" in proj1._dsn
    g1 = decode_net_objects(proj1)
    assert g1["complete"] is True
    assert g1["rebuild_complete"] is True
    bus_wires1 = [w for w in g1["wires"] if w.get("bus")]
    assert len(bus_wires1) == 8
    assert len(g1["junctions"]) == 8
    assert any(lbl["text"] == "AD[0..15]" for w in bus_wires1 for lbl in w["labels"])

    entities, _ = _entities(proj1._cdb)
    u1_pins = [nm for nm, _ in entities["U1"]["pins"]]
    ad_idx = u1_pins.index("AD[0..15]")
    ad_wire_off = struct.unpack_from("<I", proj1._dsn, proj1._components["U1"]["xy_offset"] + 25 + 4 * ad_idx)[0]
    assert ad_wire_off > 0

    c2 = Circuit.open(str(out1))
    out2 = tmp_path / "bus_roundtrip_2.pdsprj"
    c2.save(str(out2), overwrite=True)

    proj2 = Project(str(out2))
    g2 = decode_net_objects(proj2)
    assert g2["complete"] is True
    assert g2["rebuild_complete"] is True
    bus_wires2 = [w for w in g2["wires"] if w.get("bus")]
    assert len(bus_wires2) == 8
    assert len(g2["junctions"]) == 8
    assert any(lbl["text"] == "AD[0..15]" for w in bus_wires2 for lbl in w["labels"])
