# -*- coding: utf-8 -*-
"""
统一的三态可信性校验数据模型（严格落地 4 条工具可信性铁律）。

铁律映射：
  1. 三态输出：PASS / UNVERIFIED / FAIL —— 严禁把“没查到/被跳过/降级解析”报成 PASS；
  2. 三层独立交叉校验：static_pdsprj (+ static_asm) / netlist_sdf / dynamic_sim；
  3. 规则 ID 显式注册与跟踪：每条检查要么进入 checked_rules，要么带原因进入 skipped_rules；
  4. 结构化可复现证据：每条 Finding 自动附带 `rule_meta`（证据等级/适用版本/验证环境），
     整份 VerificationReport 附带 `provenance`（输入文件 SHA-256、运行环境、参数与确定性 `content_sha256`）。
"""
from __future__ import annotations

import ctypes
import hashlib
import importlib.metadata
import inspect
import json
import platform
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

import proteus_vsm_kit
from proteus_vsm_kit.config import detect_proteus_home_optional, ensure_mcp_on_path

SCHEMA_VERSION = "1.0.0"


class VerificationStatus(str, Enum):
    PASS = "PASS"
    UNVERIFIED = "UNVERIFIED"
    FAIL = "FAIL"


class Severity(str, Enum):
    ERROR = "ERROR"
    WARNING = "WARNING"
    INFO = "INFO"


_ENV_86_LIVE = "Proteus 8.6 Professional (Windows live F12)"
_ENV_86_LIB_OFFLINE = "Proteus 8.6 LIBRARY + offline pass/poison fixtures"
_ENV_OFFLINE_ENGINE = "Offline binary codec + pass/poison regression suite"
_ENV_OFFLINE_PURE = "Cross-platform offline parser + pass/poison regression suite"


def _meta(
    evidence_level: str,
    applies_to_versions: str,
    verified_versions: list[str],
    verification_env: str,
) -> dict[str, Any]:
    return {
        "evidence_level": evidence_level,
        "applies_to_versions": applies_to_versions,
        "verified_versions": verified_versions,
        "verification_env": verification_env,
    }


# 全量规则兼容边界与证据等级注册表（机器可读，防止将 8.6 特定经验误判为全版本规律）
RULE_METADATA: dict[str, dict[str, Any]] = {
    # --- Layer 1: Intel 8086 + 82xx + 7SEG (Proteus 8.6 实机 F12 实测) ---
    "8086-no-hex": _meta("live_verified", "8.x", ["8.6"], _ENV_86_LIVE),
    "8086-dbg-mem": _meta("live_verified", "8.x", ["8.6"], _ENV_86_LIVE),
    "8086-load-seg": _meta("live_verified", "8.x", ["8.6"], _ENV_86_LIVE),
    "8086-cheat-reset-cap": _meta("live_verified", "8.x", ["8.6"], _ENV_86_LIVE),
    "8086-missing-cpu-directive": _meta("live_verified", "all", ["8.6"], _ENV_86_LIVE),
    "8086-wrong-org": _meta("live_verified", "8.x", ["8.6"], _ENV_86_LIVE),
    "8086-strict-isa": _meta("live_verified", "all", ["8.6"], _ENV_86_LIVE),
    "8255-bsr-lockup-bug": _meta("live_verified", "8.6", ["8.6"], _ENV_86_LIVE),
    "8259-sp-en-vcc": _meta("hardware_invariant", "all", ["8.6"], _ENV_86_LIVE),
    "8259-trace-lag": _meta("live_verified", "8.x", ["8.6"], _ENV_86_LIVE),
    "button-locked-state1": _meta("live_verified", "8.x", ["8.6"], _ENV_86_LIVE),
    "uln2003-open-collector-ghosting": _meta("live_verified", "8.x", ["8.6"], _ENV_86_LIVE),
    # --- Layer 1: 8051 / AVR / STM32 / LCD1602 (8.6 库属性核对 + 离线夹具) ---
    "8051-ea-vpp-gnd": _meta("hardware_invariant", "all", ["8.6"], _ENV_86_LIB_OFFLINE),
    "8051-reset-stuck-high": _meta("hardware_invariant", "all", ["8.6"], _ENV_86_LIB_OFFLINE),
    "8051-p0-open-drain": _meta("hardware_invariant", "all", ["8.6"], _ENV_86_LIB_OFFLINE),
    "avr-clkdiv8-active": _meta("library_and_offline_verified", "8.x", ["8.6"], _ENV_86_LIB_OFFLINE),
    "avr-wdton-active": _meta("hardware_invariant", "all", ["8.6"], _ENV_86_LIB_OFFLINE),
    "avr-reset-stuck-low": _meta("hardware_invariant", "all", ["8.6"], _ENV_86_LIB_OFFLINE),
    "stm32-no-raw-bin": _meta("library_and_offline_verified", "8.x", ["8.6"], _ENV_86_LIB_OFFLINE),
    "stm32-boot0-high": _meta("hardware_invariant", "all", ["8.6"], _ENV_86_LIB_OFFLINE),
    "stm32-nrst-stuck-low": _meta("hardware_invariant", "all", ["8.6"], _ENV_86_LIB_OFFLINE),
    "lcd1602-rw-floating": _meta("hardware_invariant", "all", ["8.6"], _ENV_86_LIB_OFFLINE),
    "lcd1602-control-unconnected": _meta("hardware_invariant", "all", ["8.6"], _ENV_86_LIB_OFFLINE),
    "lcd1602-data-bus-invalid": _meta("hardware_invariant", "all", ["8.6"], _ENV_86_LIB_OFFLINE),
    "lcd1602-vee-shorted-vdd": _meta("hardware_invariant", "all", ["8.6"], _ENV_86_LIB_OFFLINE),
    # --- Layer 1: 底层拓扑指针与画布几何 ---
    "pdsprj-file-readable": _meta("tool_invariant", "all", ["8.6"], _ENV_OFFLINE_PURE),
    "pdsprj-graph-completeness": _meta("tool_invariant", "8.x", ["8.6"], _ENV_OFFLINE_ENGINE),
    "asm-file-readable": _meta("tool_invariant", "all", ["8.6"], _ENV_OFFLINE_PURE),
    "unconnected-bus-pin": _meta("live_verified", "8.x", ["8.6"], _ENV_86_LIVE),
    "floating-terminal": _meta("live_verified", "8.x", ["8.6"], _ENV_86_LIVE),
    "layout-oob-terminal": _meta("live_verified", "8.x", ["8.6"], _ENV_86_LIVE),
    "layout-wire-terminal-collision": _meta("live_verified", "8.x", ["8.6"], _ENV_86_LIVE),
    "layout-label-overlap": _meta("live_verified", "8.x", ["8.6"], _ENV_86_LIVE),
    "layout-terminal-symbol-collision": _meta("live_verified", "8.x", ["8.6"], _ENV_86_LIVE),
    # --- Layer 2: 真实编译网表 .SDF ---
    "sdf-exists-and-readable": _meta("tool_invariant", "8.x", ["8.6"], _ENV_OFFLINE_PURE),
    "sdf-freshness": _meta("tool_invariant", "all", ["8.6"], _ENV_OFFLINE_PURE),
    "sdf-project-match": _meta("tool_invariant", "8.x", ["8.6"], _ENV_OFFLINE_ENGINE),
    "sdf-unconnected-bus-pin": _meta("live_verified", "8.x", ["8.6"], _ENV_86_LIVE),
    "sdf-bus-continuity": _meta("live_verified", "8.x", ["8.6"], _ENV_86_LIVE),
    "sdf-8086-no-hex": _meta("live_verified", "8.x", ["8.6"], _ENV_86_LIVE),
    "sdf-8086-dbg-mem": _meta("live_verified", "8.x", ["8.6"], _ENV_86_LIVE),
    "sdf-8086-load-seg": _meta("live_verified", "8.x", ["8.6"], _ENV_86_LIVE),
    "sdf-avr-clkdiv8-active": _meta("library_and_offline_verified", "8.x", ["8.6"], _ENV_86_LIB_OFFLINE),
    "sdf-stm32-no-raw-bin": _meta("library_and_offline_verified", "8.x", ["8.6"], _ENV_86_LIB_OFFLINE),
    # --- Layer 3: 动态仿真证据 ---
    "dynamic-assertions-readable": _meta("tool_invariant", "all", ["8.6"], _ENV_OFFLINE_PURE),
    "dynamic-assertion-failed": _meta("tool_invariant", "all", ["8.6"], _ENV_OFFLINE_PURE),
    "dynamic-frame-delta": _meta("tool_invariant", "all", ["8.6"], _ENV_OFFLINE_PURE),
    "dynamic-no-state-change": _meta("tool_invariant", "all", ["8.6"], _ENV_OFFLINE_PURE),
    "dynamic-sim-log-readable": _meta("tool_invariant", "all", ["8.6"], _ENV_OFFLINE_PURE),
    "dynamic-sim-log-error": _meta("tool_invariant", "all", ["8.6"], _ENV_OFFLINE_PURE),
    "dynamic-sim-log-warning": _meta("tool_invariant", "all", ["8.6"], _ENV_OFFLINE_PURE),
    "dynamic-waveform-readable": _meta("tool_invariant", "all", ["8.6"], _ENV_OFFLINE_PURE),
    "dynamic-waveform-invalid": _meta("tool_invariant", "all", ["8.6"], _ENV_OFFLINE_PURE),
    "dynamic-waveform-stuck": _meta("tool_invariant", "all", ["8.6"], _ENV_OFFLINE_PURE),
}


def get_rule_metadata(rule_id: str) -> dict[str, Any]:
    """返回指定规则 ID 的机器可读兼容边界与证据等级元数据；未登记规则绝不虚标高可信度。"""
    meta = RULE_METADATA.get(rule_id)
    if meta is not None:
        return {
            "evidence_level": meta["evidence_level"],
            "applies_to_versions": meta["applies_to_versions"],
            "verified_versions": list(meta["verified_versions"]),
            "verification_env": meta["verification_env"],
        }
    return {
        "evidence_level": "unclassified",
        "applies_to_versions": "unknown",
        "verified_versions": [],
        "verification_env": "unknown",
    }


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def hash_file_entry(path: Path | None) -> dict[str, Any] | None:
    """为单个输入文件生成可复核的 SHA-256 与元数据指纹。"""
    if path is None:
        return None
    p = Path(path)
    if not p.exists() or not p.is_file():
        return {"name": p.name, "exists": False, "sha256": None, "size_bytes": None}
    st = p.stat()
    mtime_utc = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat().replace("+00:00", "Z")
    return {
        "name": p.name,
        "exists": True,
        "size_bytes": st.st_size,
        "mtime_utc": mtime_utc,
        "sha256": _sha256_file(p),
    }


FRAME_EXTENSIONS: tuple[str, ...] = (".png", ".bmp")


def hash_directory_entries(
    dir_path: Path | None,
    *,
    extensions: tuple[str, ...] = FRAME_EXTENSIONS,
) -> dict[str, Any] | None:
    """为仿真帧目录生成逐帧 SHA-256 清单（与 inspect_dynamic_report 保持一致，同时覆盖 PNG 与 BMP）。"""
    if dir_path is None:
        return None
    d = Path(dir_path)
    ext_set = {e.lower() for e in extensions}
    if not d.exists() or not d.is_dir():
        return {"name": d.name, "exists": False, "extensions": sorted(ext_set), "file_count": 0, "files": []}
    files = sorted(p for p in d.iterdir() if p.is_file() and p.suffix.lower() in ext_set)
    return {
        "name": d.name,
        "exists": True,
        "extensions": sorted(ext_set),
        "file_count": len(files),
        "files": [
            {"name": f.name, "size_bytes": f.stat().st_size, "sha256": _sha256_file(f)}
            for f in files
        ],
    }


def _resolve_git_dir(repo_root: Path) -> Path | None:
    """解析普通仓库的 `.git/` 目录或 Git worktree 的 `.git` 指针文件。"""
    dot_git = repo_root / ".git"
    if dot_git.is_dir():
        return dot_git
    if dot_git.is_file():
        text = dot_git.read_text(encoding="utf-8", errors="ignore").strip()
        if text.lower().startswith("gitdir:"):
            raw = text.split(":", 1)[1].strip()
            gd = Path(raw)
            if not gd.is_absolute():
                gd = (repo_root / gd).resolve()
            return gd if gd.is_dir() else None
    return None


def _read_git_head_sha(start_path: Path) -> str | None:
    """纯 Python 零子进程读取本地 git 仓库（含 Git worktree）HEAD 短哈希。"""
    cur = start_path.resolve()
    for parent in (cur, *cur.parents)[:6]:
        git_dir = _resolve_git_dir(parent)
        if git_dir is None:
            continue
        head_file = git_dir / "HEAD"
        if not head_file.is_file():
            return None
        head = head_file.read_text(encoding="utf-8", errors="ignore").strip()
        if head.startswith("ref:"):
            ref_name = head.split(":", 1)[1].strip()
            # worktree 的 refs / packed-refs 可能位于 commondir 中
            search_dirs = [git_dir]
            common_file = git_dir / "commondir"
            if common_file.is_file():
                cm = Path(common_file.read_text(encoding="utf-8", errors="ignore").strip())
                if not cm.is_absolute():
                    cm = (git_dir / cm).resolve()
                if cm.is_dir():
                    search_dirs.append(cm)
            for sdir in search_dirs:
                ref_file = sdir / ref_name
                if ref_file.is_file():
                    return ref_file.read_text(encoding="utf-8", errors="ignore").strip()[:12]
            for sdir in search_dirs:
                packed = sdir / "packed-refs"
                if packed.is_file():
                    for line in packed.read_text(encoding="utf-8", errors="ignore").splitlines():
                        if line.startswith("#") or " " not in line:
                            continue
                        sha, ref = line.split(" ", 1)
                        if ref.strip() == ref_name:
                            return sha.strip()[:12]
            return None
        return head[:12] if head else None
    return None


def detect_proteus_version(proteus_home: Path | None = None) -> str | None:
    """在 Windows 上通过 Win32 PE FileVersion 零子进程读取本机 PDS.EXE 实际版本与 Build 号。"""
    if platform.system() != "Windows":
        return None
    home = proteus_home if proteus_home is not None else detect_proteus_home_optional()
    if home is None:
        return None
    exe_path = Path(home) / "BIN" / "PDS.EXE"
    if not exe_path.is_file():
        return None
    try:
        ver = ctypes.windll.version
        path_s = str(exe_path)
        size = ver.GetFileVersionInfoSizeW(path_s, None)
        if not size:
            return None
        buf = ctypes.create_string_buffer(size)
        if not ver.GetFileVersionInfoW(path_s, 0, size, buf):
            return None
        lptr = ctypes.c_void_p()
        llen = ctypes.c_uint()
        if not ver.VerQueryValueW(buf, "\\", ctypes.byref(lptr), ctypes.byref(llen)):
            return None

        class _VS_FIXEDFILEINFO(ctypes.Structure):
            _fields_ = [
                ("dwSignature", ctypes.c_uint32),
                ("dwStrucVersion", ctypes.c_uint32),
                ("dwFileVersionMS", ctypes.c_uint32),
                ("dwFileVersionLS", ctypes.c_uint32),
                ("dwProductVersionMS", ctypes.c_uint32),
                ("dwProductVersionLS", ctypes.c_uint32),
            ]

        ffi = ctypes.cast(lptr, ctypes.POINTER(_VS_FIXEDFILEINFO)).contents
        if ffi.dwSignature != 0xFEEF04BD:
            return None
        ms, ls = ffi.dwFileVersionMS, ffi.dwFileVersionLS
        return f"{ms >> 16}.{ms & 0xFFFF}.{ls >> 16}.{ls & 0xFFFF}"
    except Exception:
        return None


def _runtime_engine_flags() -> dict[str, Any]:
    ensure_mcp_on_path()
    home = detect_proteus_home_optional()
    info: dict[str, Any] = {
        "proteus_mcp_importable": False,
        "proteus_mcp_version": None,
        "proteus_mcp_git_commit": None,
        "proteus_86_filever_814_patched": False,
        "native_bus_wire_patched": False,
        "local_proteus_detected": home is not None,
        "local_proteus_version": detect_proteus_version(home),
    }
    try:
        import proteus_mcp.engine.component_codec as cc
        import proteus_mcp.engine.wire_codec as wc

        info["proteus_mcp_importable"] = True
        cc_src = inspect.getsource(cc.Circuit.__init__)
        wc_sig = inspect.signature(wc.wire_record)
        info["proteus_86_filever_814_patched"] = '"814"' in cc_src or "'814'" in cc_src
        info["native_bus_wire_patched"] = hasattr(cc.Circuit, "add_bus_taps") and ("bus" in wc_sig.parameters)

        # 1. 优先读取本地源码检出的 .git HEAD，其次读取 pip VCS 安装的 direct_url.json
        git_sha = _read_git_head_sha(Path(cc.__file__).parent)
        try:
            dist = importlib.metadata.distribution("proteus-mcp")
            info["proteus_mcp_version"] = dist.version
            if git_sha is None:
                direct = dist.read_text("direct_url.json")
                if direct:
                    vcs = json.loads(direct).get("vcs_info") or {}
                    cid = vcs.get("commit_id")
                    if isinstance(cid, str) and cid:
                        git_sha = cid[:12]
        except importlib.metadata.PackageNotFoundError:
            pass
        info["proteus_mcp_git_commit"] = git_sha
    except Exception:
        pass
    return info


_VOLATILE_TIME_KEYS: frozenset[str] = frozenset({"sdf_mtime", "pdsprj_mtime", "lag_seconds", "mtime_utc"})


def _strip_volatile_time_evidence(ev: Any) -> Any:
    if isinstance(ev, dict):
        return {k: _strip_volatile_time_evidence(v) for k, v in ev.items() if k not in _VOLATILE_TIME_KEYS}
    if isinstance(ev, list):
        return [_strip_volatile_time_evidence(x) for x in ev]
    return ev


def _stable_findings_for_result_digest(findings_list: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """规范化核心判定 Findings（剥离 sdf-freshness 易变时间戳与相差秒数，保留规则/级别/目标与结论语义）。"""
    out: list[dict[str, Any]] = []
    for f in findings_list:
        if f.get("rule_id") == "sdf-freshness":
            out.append({
                "layer": f.get("layer"),
                "rule_id": "sdf-freshness",
                "severity": f.get("severity"),
                "target": f.get("target"),
                "freshness_verdict": "stale",
                "rule_meta": f.get("rule_meta"),
            })
        else:
            item = dict(f)
            item["evidence"] = _strip_volatile_time_evidence(f.get("evidence", {}))
            out.append(item)
    return out


def _stable_skipped_for_result_digest(skipped_list: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """规范化 SkippedRules（剥离 sdf-freshness 的具体 mtime 数值与 lag_seconds，精准区分 stale 与 not_evaluated）。"""
    out: list[dict[str, Any]] = []
    for s in skipped_list:
        if s.get("rule_id") == "sdf-freshness":
            ev = s.get("evidence") or {}
            verdict = "stale" if ("lag_seconds" in ev or "sdf_mtime" in ev) else "not_evaluated"
            out.append({
                "layer": s.get("layer"),
                "rule_id": "sdf-freshness",
                "freshness_verdict": verdict,
            })
        else:
            item = dict(s)
            if "evidence" in item:
                item["evidence"] = _strip_volatile_time_evidence(item["evidence"])
            out.append(item)
    return out


def _stable_inputs_for_result_digest(raw_inputs: dict[str, Any]) -> dict[str, Any]:
    """提取与文件系统时间戳无关的输入内容指纹（剥离 mtime_utc），供跨机稳定比对 result_sha256。"""
    stable: dict[str, Any] = {}
    for key, val in raw_inputs.items():
        if not isinstance(val, dict):
            stable[key] = val
            continue
        if "files" in val and isinstance(val["files"], list):
            stable[key] = {
                "name": val.get("name"),
                "exists": val.get("exists"),
                "extensions": val.get("extensions"),
                "file_count": val.get("file_count"),
                "files": [
                    {"name": f.get("name"), "size_bytes": f.get("size_bytes"), "sha256": f.get("sha256")}
                    for f in val["files"]
                ],
            }
        else:
            stable[key] = {
                "name": val.get("name"),
                "exists": val.get("exists"),
                "size_bytes": val.get("size_bytes"),
                "sha256": val.get("sha256"),
            }
    return stable


def build_provenance(
    *,
    mode: str,
    pdsprj_path: Path | None = None,
    asm_path: Path | None = None,
    sdf_path: Path | None = None,
    dynamic_json: Path | None = None,
    frames_dir: Path | None = None,
    sim_log: Path | None = None,
    waveform_csv: Path | None = None,
    parameters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """构建可复现验证报告的溯源块（时间戳 + 工具与引擎版本 + 全输入 SHA-256 + 输入参数）。"""
    inputs: dict[str, Any] = {}
    for key, fp in (
        ("pdsprj", pdsprj_path),
        ("asm", asm_path),
        ("sdf", sdf_path),
        ("dynamic_json", dynamic_json),
        ("sim_log", sim_log),
        ("waveform_csv", waveform_csv),
    ):
        entry = hash_file_entry(fp)
        if entry is not None:
            inputs[key] = entry
    if frames_dir is not None:
        inputs["frames_dir"] = hash_directory_entries(frames_dir)

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "mode": mode,
        "tool": {
            "name": "proteus-vsm-kit",
            "version": proteus_vsm_kit.__version__,
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "environment": _runtime_engine_flags(),
        "inputs": inputs,
        "parameters": dict(parameters or {}),
    }


@dataclass
class Finding:
    rule_id: str
    severity: str
    target: str
    message: str
    evidence: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "severity": self.severity,
            "target": self.target,
            "message": self.message,
            "evidence": self.evidence,
            "rule_meta": get_rule_metadata(self.rule_id),
        }


@dataclass
class SkippedRule:
    rule_id: str
    reason: str
    evidence: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "rule_id": self.rule_id,
            "reason": self.reason,
        }
        if self.evidence:
            data["evidence"] = self.evidence
        return data


@dataclass
class LayerReport:
    layer: str
    status: str
    checked_rules: list[str] = field(default_factory=list)
    skipped_rules: list[SkippedRule] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    evidence: dict[str, Any] = field(default_factory=dict)
    summary: str = ""

    def recompute_status(self, *, force_unverified_reason: str | None = None) -> str:
        """按铁律 1 严格计算本层三态结果：ERROR -> FAIL；任何跳过/未验证 -> UNVERIFIED；否则 PASS。"""
        has_error = any(f.severity == Severity.ERROR.value for f in self.findings)
        if has_error:
            self.status = VerificationStatus.FAIL.value
        elif self.skipped_rules or force_unverified_reason or not self.checked_rules:
            self.status = VerificationStatus.UNVERIFIED.value
            if force_unverified_reason and not self.summary:
                self.summary = force_unverified_reason
        else:
            self.status = VerificationStatus.PASS.value
        return self.status

    @property
    def error_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == Severity.ERROR.value)

    @property
    def warning_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == Severity.WARNING.value)

    def to_dict(self) -> dict[str, Any]:
        return {
            "layer": self.layer,
            "status": self.status,
            "summary": self.summary,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "checked_rules": list(self.checked_rules),
            "skipped_rules": [s.to_dict() for s in self.skipped_rules],
            "findings": [f.to_dict() for f in self.findings],
            "evidence": self.evidence,
        }


def combine_statuses(statuses: list[str]) -> str:
    """木桶聚合规则：FAIL > UNVERIFIED > PASS；空列表返回 UNVERIFIED。"""
    if not statuses:
        return VerificationStatus.UNVERIFIED.value
    if VerificationStatus.FAIL.value in statuses:
        return VerificationStatus.FAIL.value
    if VerificationStatus.UNVERIFIED.value in statuses:
        return VerificationStatus.UNVERIFIED.value
    if all(s == VerificationStatus.PASS.value for s in statuses):
        return VerificationStatus.PASS.value
    return VerificationStatus.UNVERIFIED.value


@dataclass
class VerificationReport:
    target: str
    layers: dict[str, LayerReport] = field(default_factory=dict)
    devices: list[str] = field(default_factory=list)
    quirks: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    provenance: dict[str, Any] = field(default_factory=dict)
    schema_version: str = SCHEMA_VERSION

    @property
    def overall_status(self) -> str:
        return combine_statuses([layer.status for layer in self.layers.values()])

    def scope_status(self, layer_names: list[str]) -> str:
        selected = [self.layers[n].status for n in layer_names if n in self.layers]
        return combine_statuses(selected)

    @property
    def checked_rules(self) -> list[str]:
        seen: list[str] = []
        for layer in self.layers.values():
            for r in layer.checked_rules:
                if r not in seen:
                    seen.append(r)
        return seen

    @property
    def skipped_rules(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for layer in self.layers.values():
            for s in layer.skipped_rules:
                d = s.to_dict()
                d["layer"] = layer.layer
                out.append(d)
        return out

    @property
    def findings(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for layer in self.layers.values():
            for f in layer.findings:
                d = f.to_dict()
                d["layer"] = layer.layer
                out.append(d)
        return out

    @property
    def unverified_layers(self) -> list[str]:
        return [name for name, layer in self.layers.items() if layer.status == VerificationStatus.UNVERIFIED.value]

    def to_dict(self) -> dict[str, Any]:
        static_names = [n for n in ("static_pdsprj", "static_asm") if n in self.layers]
        layers_dict = {name: layer.to_dict() for name, layer in self.layers.items()}
        checked = self.checked_rules
        skipped = self.skipped_rules
        findings_list = self.findings
        static_st = self.scope_status(static_names) if static_names else VerificationStatus.UNVERIFIED.value

        # 1. result_sha256：确定性核心判定摘要（剥离文件 mtime_utc、生成时间与环境差异，同内容同判定跨机一致）
        raw_inputs = self.provenance.get("inputs", {}) if self.provenance else {}
        canonical_core = {
            "schema_version": self.schema_version,
            "target": self.target,
            "status": self.overall_status,
            "static_status": static_st,
            "devices": list(self.devices),
            "checked_rules": checked,
            "skipped_rules": _stable_skipped_for_result_digest(skipped),
            "findings": _stable_findings_for_result_digest(findings_list),
            "inputs": _stable_inputs_for_result_digest(raw_inputs),
            "parameters": self.provenance.get("parameters", {}) if self.provenance else {},
        }
        result_sha256 = hashlib.sha256(
            json.dumps(canonical_core, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

        prov = dict(self.provenance) if self.provenance else {}
        prov.pop("receipt_sha256", None)
        prov["result_sha256"] = result_sha256
        prov["content_sha256"] = result_sha256  # 向后兼容别名

        out: dict[str, Any] = {
            "schema_version": self.schema_version,
            "target": self.target,
            "status": self.overall_status,
            "static_status": static_st,
            "unverified_layers": self.unverified_layers,
            "devices": list(self.devices),
            "checked_rules": checked,
            "skipped_rules": skipped,
            "findings": findings_list,
            "layers": layers_dict,
            "quirks": self.quirks,
            "provenance": prov,
            "metadata": self.metadata,
        }
        # 2. receipt_sha256：完整凭证一致性校验摘要（覆盖完整 layers 证据、mtime_utc、工具、环境与 metadata；非非对称数字签名）
        receipt_sha256 = hashlib.sha256(
            json.dumps(out, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        out["provenance"]["receipt_sha256"] = receipt_sha256
        return out

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    def write_json(self, out_path: Path, *, indent: int = 2) -> Path:
        """将可复现的结构化校验凭证写入指定 JSON 文件。"""
        dest = Path(out_path).resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(self.to_json(indent=indent) + "\n", encoding="utf-8")
        return dest


def verify_receipt_integrity(report_dict: dict[str, Any]) -> bool:
    """执行完整凭证一致性校验（核对 `provenance.receipt_sha256`，可检测损坏或未重算摘要的修改，非数字签名）。"""
    prov = report_dict.get("provenance")
    if not isinstance(prov, dict) or not isinstance(prov.get("receipt_sha256"), str):
        return False
    expected = prov["receipt_sha256"]
    cloned = json.loads(json.dumps(report_dict))
    cloned["provenance"].pop("receipt_sha256", None)
    actual = hashlib.sha256(
        json.dumps(cloned, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return actual == expected


def make_unverified_layer(layer: str, rule_id: str, reason: str, evidence: dict[str, Any] | None = None) -> LayerReport:
    """构造一个显式未验证层级（严禁静默留空或伪报 PASS）。"""
    return LayerReport(
        layer=layer,
        status=VerificationStatus.UNVERIFIED.value,
        checked_rules=[],
        skipped_rules=[SkippedRule(rule_id=rule_id, reason=reason, evidence=evidence or {})],
        findings=[],
        evidence=evidence or {},
        summary=reason,
    )


def format_report_text(report: VerificationReport, *, show_quirks: bool = True) -> str:
    """将结构化报告渲染为清晰的人类可读文本（突出三态状态、未验证清单与规则适用版本）。"""
    data = report.to_dict()
    lines: list[str] = []
    lines.append(f"=== Proteus VSM 可信性校验报告: {data['target']} ===")
    lines.append(
        f"Overall Status : [{data['status']}]"
        + (f"  |  Static Scope: [{data['static_status']}]" if "static_pdsprj" in report.layers or "static_asm" in report.layers else "")
    )
    if data["unverified_layers"]:
        lines.append(f"Unverified     : {', '.join(data['unverified_layers'])}")
    lines.append(
        f"Rules Summary  : checked={len(data['checked_rules'])}, "
        f"skipped={len(data['skipped_rules'])}, findings={len(data['findings'])}"
    )
    prov = data.get("provenance") or {}
    if prov.get("result_sha256"):
        r_short = prov["result_sha256"][:16]
        rcpt_short = (prov.get("receipt_sha256") or "")[:16]
        lines.append(f"Digests (SHA256): result={r_short}... | receipt={rcpt_short}...")

    for lname, ldata in data["layers"].items():
        lines.append(f"\n[{ldata['status']:10s}] Layer: {lname} — {ldata['summary'] or 'completed'}")
        lines.append(f"  checked_rules ({len(ldata['checked_rules'])}): {', '.join(ldata['checked_rules']) or '(none)'}")
        if ldata["skipped_rules"]:
            lines.append(f"  skipped_rules ({len(ldata['skipped_rules'])}):")
            for s in ldata["skipped_rules"]:
                lines.append(f"    - {s['rule_id']}: {s['reason']}")
        if ldata["findings"]:
            for f in ldata["findings"]:
                rm = f.get("rule_meta") or {}
                tag = f" [{rm.get('evidence_level', '')}, v:{rm.get('applies_to_versions', '')}]" if rm else ""
                lines.append(f"  [{f['severity']:7s}] ({f['rule_id']}{tag}) {f['target']}: {f['message']}")
        elif ldata["status"] == VerificationStatus.PASS.value:
            lines.append("  (0 错误，0 警告，本层规则全部实际执行)")

    if show_quirks and data["quirks"]:
        lines.append("\n--- 按需加载的关联芯片规则摘要 ---")
        for card in data["quirks"]:
            ev_lvl = card.get("evidence_level", "")
            ver_list = ",".join(card.get("verified_versions", []))
            meta_tag = f" [{ev_lvl} | verified:{ver_list}]" if ev_lvl else ""
            lines.append(f"=== [{card['device']}] {card['summary']} ({card.get('model_dll', '')}){meta_tag} ===")
            if card.get("required_properties"):
                lines.append("  必设属性:")
                for k, v in card["required_properties"].items():
                    lines.append(f"    - {k}: {v}")
            for q in card.get("quirks", []):
                q_tag = f" ({q.get('evidence_level')}, applies:{q.get('applies_to_versions')})" if q.get("evidence_level") else ""
                lines.append(f"  [{q['severity']}] {q['id']}{q_tag}: {q['title']}")
                lines.append(f"          {q['detail']}")
    return "\n".join(lines)
