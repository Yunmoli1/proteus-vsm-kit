# -*- coding: utf-8 -*-
"""
规则兼容边界元数据 (`rule_meta`)、环境能力矩阵 (`doctor`) 与可复现验证凭证 (`provenance` / `--out`) 回归测试。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from proteus_vsm_kit import cli, context_export, sim_inspector, verification, vsm_advisor
from tests.conftest import TRAFFIC_ASM, TRAFFIC_PDS, build_valid_traffic_sdf

VALID_EVIDENCE_LEVELS = {
    "live_verified",
    "library_and_offline_verified",
    "hardware_invariant",
    "tool_invariant",
}
VALID_VERSION_SCOPES = {"8.6", "8.x", "all"}


# =====================================================================
# 一、跨平台纯 Python 测试（Ubuntu / Windows 通用）
# =====================================================================

def test_all_knowledge_cards_and_quirks_have_machine_readable_metadata():
    cards = vsm_advisor.load_all_cards()
    assert len(cards) == 9

    quirk_by_id: dict[str, dict] = {}
    for card in cards:
        assert card["evidence_level"] in VALID_EVIDENCE_LEVELS, card["device"]
        assert isinstance(card["verified_versions"], list) and card["verified_versions"], card["device"]
        assert isinstance(card["verification_env"], str) and card["verification_env"], card["device"]
        for q in card["quirks"]:
            assert q["evidence_level"] in VALID_EVIDENCE_LEVELS, q["id"]
            assert q["applies_to_versions"] in VALID_VERSION_SCOPES, q["id"]
            assert isinstance(q["verified_versions"], list) and q["verified_versions"], q["id"]
            assert isinstance(q["verification_env"], str) and q["verification_env"], q["id"]
            quirk_by_id[q["id"]] = q

    # 精确区分 8.6 特定 DLL Bug vs 跨版本通用硬件铁律 vs 器件库+离线验证
    assert quirk_by_id["8255-bsr-lockup-bug"]["evidence_level"] == "live_verified"
    assert quirk_by_id["8255-bsr-lockup-bug"]["applies_to_versions"] == "8.6"
    assert quirk_by_id["stm32-boot0-high"]["evidence_level"] == "hardware_invariant"
    assert quirk_by_id["stm32-boot0-high"]["applies_to_versions"] == "all"
    assert quirk_by_id["avr-clkdiv8-active"]["evidence_level"] == "library_and_offline_verified"
    assert quirk_by_id["avr-clkdiv8-active"]["applies_to_versions"] == "8.x"


def test_every_registered_rule_has_explicit_rule_metadata_and_finding_attachment(tmp_path: Path):
    import ast
    from proteus_vsm_kit.config import PACKAGE_ROOT

    # 1. 全量注册规则 + 源码 AST 扫描全部 Finding(rule_id="...") 字面量，强制 100% 显式登记
    ast_finding_rules: set[str] = set()
    for fp in sorted(PACKAGE_ROOT.glob("*.py")):
        tree = ast.parse(fp.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Finding":
                for kw in node.keywords:
                    if kw.arg == "rule_id" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                        ast_finding_rules.add(kw.value.value)

    all_rules = (
        set(vsm_advisor.STATIC_PDSPRJ_RULES)
        | set(vsm_advisor.STATIC_ASM_RULES)
        | set(sim_inspector.SDF_CORE_RULES)
        | ast_finding_rules
    )
    for r in all_rules:
        assert r in verification.RULE_METADATA, f"Rule {r!r} missing from RULE_METADATA registry"
        meta = verification.get_rule_metadata(r)
        assert meta["evidence_level"] in VALID_EVIDENCE_LEVELS
        assert meta["applies_to_versions"] in VALID_VERSION_SCOPES
        assert meta["verified_versions"]
        assert meta["verification_env"]

    # 2. 未注册规则绝不得自动获得高可信度，必须诚实落入 unclassified/unknown
    unknown_meta = verification.get_rule_metadata("hypothetical-unregistered-rule")
    assert unknown_meta == {
        "evidence_level": "unclassified",
        "applies_to_versions": "unknown",
        "verified_versions": [],
        "verification_env": "unknown",
    }

    # 3. 实际触发一条 .asm 规则，验证 Finding.to_dict() 自动附加 rule_meta
    bad_asm = tmp_path / "bsr.asm"
    bad_asm.write_text("CPU 8086\nORG 0x0000\n  mov dx, PPI_CTL\n  mov al, 0x09\n  out dx, al\n", encoding="utf-8")
    layer = vsm_advisor.lint_asm_report(bad_asm)
    f_dict = next(f.to_dict() for f in layer.findings if f.rule_id == "8255-bsr-lockup-bug")
    assert f_dict["rule_meta"]["evidence_level"] == "live_verified"
    assert f_dict["rule_meta"]["applies_to_versions"] == "8.6"


def test_doctor_capabilities_matrix_and_remediation(monkeypatch):
    info = context_export.run_doctor()
    expected_caps = {
        "quirks",
        "asm_lint",
        "sdf_inspect",
        "dynamic_verify",
        "pdsprj_lint_813_plus",
        "pdsprj_lint_86",
        "native_bus_build_offline",
        "native_bus_build_from_library",
        "local_samples_and_help",
        "live_gui_run_f12",
    }
    assert expected_caps <= set(info["capabilities"].keys())
    assert info["capabilities"]["quirks"] is True
    assert info["capabilities"]["asm_lint"] is True
    assert info["capabilities"]["sdf_inspect"] is True
    assert isinstance(info["remediation"], list)

    # 模拟无本机 Proteus 时仍应给出清晰的 optional 修复建议而不报错
    monkeypatch.setattr(context_export, "detect_proteus_home_optional", lambda: None)
    info_no_p = context_export.run_doctor()
    assert info_no_p["capabilities"]["local_samples_and_help"] is False
    if info_no_p["package"]["platform"].startswith("Windows"):
        assert any(r["issue"] == "local_proteus_not_detected" and "PROTEUS_HOME" in r["command"] for r in info_no_p["remediation"])


def test_reproducible_sdf_report_provenance_sha256_and_out_file(tmp_path: Path):
    sdf = tmp_path / "demo.SDF"
    sdf.write_text(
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
    expected_hash = hashlib.sha256(sdf.read_bytes()).hexdigest()

    out1 = tmp_path / "reports" / "r1.json"
    out2 = tmp_path / "reports" / "r2.json"
    assert cli.main(["sdf", str(sdf), "--out", str(out1), "--strict"]) == 0
    assert cli.main(["sdf", str(sdf), "--out", str(out2), "--strict"]) == 0

    d1 = json.loads(out1.read_text(encoding="utf-8"))
    d2 = json.loads(out2.read_text(encoding="utf-8"))

    assert d1["status"] == "PASS"
    assert d1["provenance"]["inputs"]["sdf"]["sha256"] == expected_hash
    assert d1["provenance"]["generated_at_utc"].endswith("Z")
    assert d1["provenance"]["tool"]["name"] == "proteus-vsm-kit"
    # 相同输入与参数下，确定性 result_sha256（及兼容别名 content_sha256）必须完全一致，且两份凭证验签均通过
    assert len(d1["provenance"]["result_sha256"]) == 64
    assert len(d1["provenance"]["receipt_sha256"]) == 64
    assert d1["provenance"]["result_sha256"] == d1["provenance"]["content_sha256"]
    assert d1["provenance"]["result_sha256"] == d2["provenance"]["result_sha256"]
    assert verification.verify_receipt_integrity(d1) is True
    assert verification.verify_receipt_integrity(d2) is True

    # 仅修改文件 mtime（内容字节完全不变）-> result_sha256 必须保持严格不变，而 receipt_sha256 因包含 mtime_utc 应变化
    import os

    old_mtime = sdf.stat().st_mtime
    os.utime(sdf, (old_mtime + 3600.0, old_mtime + 3600.0))
    out_mtime = tmp_path / "reports" / "r_mtime.json"
    assert cli.main(["sdf", str(sdf), "--out", str(out_mtime), "--strict"]) == 0
    d_mtime = json.loads(out_mtime.read_text(encoding="utf-8"))
    assert d_mtime["provenance"]["inputs"]["sdf"]["mtime_utc"] != d1["provenance"]["inputs"]["sdf"]["mtime_utc"]
    assert d_mtime["provenance"]["result_sha256"] == d1["provenance"]["result_sha256"]
    assert d_mtime["provenance"]["receipt_sha256"] != d1["provenance"]["receipt_sha256"]
    assert verification.verify_receipt_integrity(d_mtime) is True

    # 修改整份凭证任意字段且不重算摘要 -> receipt_sha256 一致性校验必须失败
    tampered = json.loads(json.dumps(d1))
    tampered["layers"]["netlist_sdf"]["summary"] = "MODIFIED SUMMARY"
    assert verification.verify_receipt_integrity(tampered) is False

    # 篡改输入文件 1 字节 -> 输入哈希与报告摘要均应立即变化
    sdf.write_text(sdf.read_text(encoding="latin-1") + "\n", encoding="latin-1")
    out3 = tmp_path / "reports" / "r3.json"
    assert cli.main(["sdf", str(sdf), "--out", str(out3), "--strict"]) == 0
    d3 = json.loads(out3.read_text(encoding="utf-8"))
    assert d3["provenance"]["inputs"]["sdf"]["sha256"] != expected_hash
    assert d3["provenance"]["result_sha256"] != d1["provenance"]["result_sha256"]
    assert verification.verify_receipt_integrity(d3) is True


def test_bmp_and_png_frames_both_hashed_in_provenance(tmp_path: Path):
    """验证 .bmp 与 .png 帧都会进入 provenance.inputs.frames_dir 的 SHA-256 清单。"""
    fdir = tmp_path / "mixed_frames"
    fdir.mkdir()
    (fdir / "f0.bmp").write_bytes(b"BM_FRAME_0")
    (fdir / "f1.BMP").write_bytes(b"BM_FRAME_1")
    (fdir / "f2.png").write_bytes(b"PNG_FRAME_2")
    (fdir / "notes.txt").write_text("ignored", encoding="utf-8")

    entry = verification.hash_directory_entries(fdir)
    assert entry is not None
    assert entry["file_count"] == 3
    names = [f["name"] for f in entry["files"]]
    assert names == ["f0.bmp", "f1.BMP", "f2.png"]
    assert entry["files"][0]["sha256"] == hashlib.sha256(b"BM_FRAME_0").hexdigest()


def test_git_worktree_head_sha_resolution(tmp_path: Path):
    """验证 _read_git_head_sha 同时支持普通 .git 目录与 Git worktree 的 .git 指针文件。"""
    main_git = tmp_path / "main_repo" / ".git"
    wt_git = main_git / "worktrees" / "wt1"
    (main_git / "refs" / "heads").mkdir(parents=True)
    wt_git.mkdir(parents=True)
    (main_git / "refs" / "heads" / "feat-bus").write_text("abcdef1234567890abcdef1234567890abcdef12\n", encoding="utf-8")
    (wt_git / "HEAD").write_text("ref: refs/heads/feat-bus\n", encoding="utf-8")
    (wt_git / "commondir").write_text("../..\n", encoding="utf-8")

    wt_dir = tmp_path / "wt1_checkout"
    nested = wt_dir / "src" / "pkg"
    nested.mkdir(parents=True)
    (wt_dir / ".git").write_text(f"gitdir: {wt_git}\n", encoding="utf-8")

    assert verification._read_git_head_sha(nested) == "abcdef123456"

    # 同步验证 sdf-freshness SkippedRule 在“过期”与“未评估（如工程不存在）”两种场景下语义区分准确
    norm_stale = verification._stable_skipped_for_result_digest([
        {"layer": "netlist_sdf", "rule_id": "sdf-freshness", "reason": "older", "evidence": {"lag_seconds": 12.5}}
    ])
    norm_unv = verification._stable_skipped_for_result_digest([
        {"layer": "netlist_sdf", "rule_id": "sdf-freshness", "reason": "Reference project path does not exist"}
    ])
    assert norm_stale[0]["freshness_verdict"] == "stale"
    assert norm_unv[0]["freshness_verdict"] == "not_evaluated"


# =====================================================================
# 二、完整三层可复现验证凭证测试（需 proteus_mcp.engine）
# =====================================================================

@pytest.mark.needs_engine
def test_full_three_layer_verify_out_receipt_and_lint_out(tmp_path: Path):
    sdf = build_valid_traffic_sdf(tmp_path / "LISA_PROV.SDF")
    dyn = tmp_path / "dyn.json"
    dyn.write_text(json.dumps({"source": "MCPBRIDGE", "assertions": [{"name": "countdown", "passed": True}]}), encoding="utf-8")
    sim_log = tmp_path / "sim.log"
    sim_log.write_text("Simulation started.\nSimulation stopped cleanly.\n", encoding="utf-8")
    wave = tmp_path / "wave.csv"
    wave.write_text("TIME,IRQ0\n0.000,0.0\n0.010,5.0\n0.020,0.0\n0.030,5.0\n", encoding="utf-8")
    frames = tmp_path / "frames"
    frames.mkdir()
    (frames / "f0.png").write_bytes(b"FRAME_A")
    (frames / "f1.png").write_bytes(b"FRAME_B")

    receipt = tmp_path / "verify_receipt.json"
    rc = cli.main([
        "verify",
        str(TRAFFIC_PDS),
        "--asm", str(TRAFFIC_ASM),
        "--sdf", str(sdf),
        "--dynamic", str(dyn),
        "--frames-dir", str(frames),
        "--sim-log", str(sim_log),
        "--waveform-csv", str(wave),
        "--min-transitions", "2",
        "--out", str(receipt),
        "--strict",
    ])
    assert rc == 0
    data = json.loads(receipt.read_text(encoding="utf-8"))
    assert data["status"] == "PASS"

    prov = data["provenance"]
    assert prov["mode"] == "three_layer_verify"
    assert prov["parameters"]["min_transitions"] == 2
    assert prov["environment"]["proteus_mcp_importable"] is True
    assert prov["environment"]["proteus_mcp_git_commit"] is not None
    assert set(prov["inputs"].keys()) == {"pdsprj", "asm", "sdf", "dynamic_json", "sim_log", "waveform_csv", "frames_dir"}
    assert prov["inputs"]["pdsprj"]["sha256"] == hashlib.sha256(TRAFFIC_PDS.read_bytes()).hexdigest()
    assert prov["inputs"]["frames_dir"]["file_count"] == 2
    assert len(prov["inputs"]["frames_dir"]["files"][0]["sha256"]) == 64

    # lint --out 与 context --out 同样可用
    lint_out = tmp_path / "lint_receipt.json"
    assert cli.main(["lint", str(TRAFFIC_PDS), "--asm", str(TRAFFIC_ASM), "--out", str(lint_out), "--strict"]) == 0
    lint_data = json.loads(lint_out.read_text(encoding="utf-8"))
    assert lint_data["static_status"] == "PASS"
    assert lint_data["provenance"]["inputs"]["pdsprj"]["sha256"] == prov["inputs"]["pdsprj"]["sha256"]

    ctx_out = tmp_path / "ctx_snapshot.json"
    assert cli.main(["context", str(TRAFFIC_PDS), "--out", str(ctx_out), "--strict"]) == 0
    assert json.loads(ctx_out.read_text(encoding="utf-8"))["snapshot_status"] == "PASS"


@pytest.mark.needs_engine
def test_three_layer_verify_result_sha256_stale_and_fresh_time_invariance(tmp_path: Path):
    """三层验证 (--project + --sdf) 下验证：
    1. 两份内容相同、均判定为过期的报告，即使相差秒数不同，result_sha256 必须完全一致（而 receipt_sha256 不同）；
    2. 两份内容相同、均判定为新鲜的报告，修改具体 mtime 后 result_sha256 必须一致；
    3. 一份新鲜 (PASS) vs 一份过期 (UNVERIFIED)，result_sha256 必须不同。
    """
    import os

    sdf = build_valid_traffic_sdf(tmp_path / "LISA_INV.SDF")
    dyn = tmp_path / "dyn.json"
    dyn.write_text(json.dumps({"source": "MCPBRIDGE", "assertions": [{"name": "ok", "passed": True}]}), encoding="utf-8")
    proj_mtime = TRAFFIC_PDS.stat().st_mtime

    def run_verify(out_name: str, sdf_mtime: float) -> dict:
        os.utime(sdf, (sdf_mtime, sdf_mtime))
        out_p = tmp_path / out_name
        cli.main([
            "verify",
            str(TRAFFIC_PDS),
            "--asm", str(TRAFFIC_ASM),
            "--sdf", str(sdf),
            "--dynamic", str(dyn),
            "--out", str(out_p),
        ])
        return json.loads(out_p.read_text(encoding="utf-8"))

    # 1. 两份均过期，时间差分别为 10s 和 500s -> 同结论 UNVERIFIED，result_sha256 一致，receipt_sha256 不同且均验签通过
    stale_10s = run_verify("stale_10s.json", proj_mtime - 10.0)
    stale_500s = run_verify("stale_500s.json", proj_mtime - 500.0)
    assert stale_10s["status"] == "UNVERIFIED"
    assert stale_500s["status"] == "UNVERIFIED"
    assert stale_10s["provenance"]["result_sha256"] == stale_500s["provenance"]["result_sha256"]
    assert stale_10s["provenance"]["receipt_sha256"] != stale_500s["provenance"]["receipt_sha256"]
    # 完整原始时间证据仍保留在 findings/skipped_rules 中供审计
    assert stale_10s["layers"]["netlist_sdf"]["skipped_rules"][0]["evidence"]["lag_seconds"] != stale_500s["layers"]["netlist_sdf"]["skipped_rules"][0]["evidence"]["lag_seconds"]
    assert verification.verify_receipt_integrity(stale_10s) is True
    assert verification.verify_receipt_integrity(stale_500s) is True

    # 2. 两份均新鲜 (+10s 与 +3600s) -> 同结论 PASS，result_sha256 一致
    fresh_10s = run_verify("fresh_10s.json", proj_mtime + 10.0)
    fresh_3600s = run_verify("fresh_3600s.json", proj_mtime + 3600.0)
    assert fresh_10s["status"] == "PASS"
    assert fresh_3600s["status"] == "PASS"
    assert fresh_10s["provenance"]["result_sha256"] == fresh_3600s["provenance"]["result_sha256"]
    assert fresh_10s["provenance"]["receipt_sha256"] != fresh_3600s["provenance"]["receipt_sha256"]

    # 3. 新鲜 (PASS) vs 过期 (UNVERIFIED) -> result_sha256 必须不同
    assert fresh_10s["provenance"]["result_sha256"] != stale_10s["provenance"]["result_sha256"]
