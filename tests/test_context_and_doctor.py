# -*- coding: utf-8 -*-
"""
环境体检 (`proteus-vsm doctor`) 与电路上下文快照 (`proteus-vsm context`) 回归测试。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from proteus_vsm_kit import cli, context_export
from tests.conftest import CLOCK_PDS, TRAFFIC_ASM, TRAFFIC_PDS, build_valid_traffic_sdf


def test_doctor_reports_bundled_resources_and_cli_json(capsys):
    info = context_export.run_doctor()
    assert info["bundled_resources"]["ok"] is True
    assert info["bundled_resources"]["knowledge_count"] >= 5
    assert info["bundled_resources"]["base_template_exists"] is True
    assert info["bundled_resources"]["gui_automation_scripts"] >= 35

    rc = cli.main(["doctor", "--json"])
    assert rc in (0, 2)
    payload = json.loads(capsys.readouterr().out)
    assert payload["package"]["name"] == "proteus-vsm-kit"
    assert "engine" in payload
    assert "local_proteus" in payload


@pytest.mark.needs_engine
def test_doctor_confirms_patched_86_and_bus_wire_engine():
    info = context_export.run_doctor()
    assert info["status"] == "PASS"
    assert info["engine"]["importable"] is True
    assert info["engine"]["proteus_86_filever_814_patched"] is True
    assert info["engine"]["native_bus_wire_patched"] is True


@pytest.mark.needs_engine
def test_context_export_pass_complete_and_gui_unverified(tmp_path: Path, capsys):
    sdf = build_valid_traffic_sdf(tmp_path / "LISA_CTX.SDF")

    # 1. 完整工程 Traffic_CLEAN + asm + sdf -> snapshot_status == PASS
    ctx_ok = context_export.export_context(TRAFFIC_PDS, asm_path=TRAFFIC_ASM, sdf_path=sdf)
    assert ctx_ok["snapshot_status"] == "PASS"
    assert ctx_ok["graph_complete"] is True
    assert ctx_ok["component_count"] == 41
    assert ctx_ok["net_count"] > 20
    assert ctx_ok["sdf_netlist"]["status"] == "PASS"
    assert any(c["ref"] == "U1" and c["properties"].get("PROGRAM") == "traffic.com" for c in ctx_ok["components"])
    assert any(q["device"] == "8086" for q in ctx_ok["matched_quirks"])

    # 2. 含 2 个孤立 0x01 节点的 Clock_CLEAN -> snapshot_status 必须为 UNVERIFIED（不伪报 PASS），且仍完整导出器件与网表
    ctx_clock = context_export.export_context(CLOCK_PDS)
    assert ctx_clock["snapshot_status"] == "UNVERIFIED"
    assert ctx_clock["graph_complete"] is False
    assert ctx_clock["component_count"] >= 20
    assert ctx_clock["net_count"] > 20

    # 3. CLI `proteus-vsm context ... --json --strict` 契约验证
    rc = cli.main(["context", str(TRAFFIC_PDS), "--asm", str(TRAFFIC_ASM), "--sdf", str(sdf), "--json", "--strict"])
    assert rc == 0
    cli_payload = json.loads(capsys.readouterr().out)
    assert cli_payload["snapshot_status"] == "PASS"
    assert cli_payload["target"] == "Traffic_CLEAN.pdsprj"

    rc_unv = cli.main(["context", str(CLOCK_PDS), "--json", "--strict"])
    assert rc_unv == 2
    assert json.loads(capsys.readouterr().out)["snapshot_status"] == "UNVERIFIED"
