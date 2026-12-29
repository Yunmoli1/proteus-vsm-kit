# -*- coding: utf-8 -*-
"""
统一的三态可信性校验数据模型（严格落地 4 条工具可信性铁律）。

铁律映射：
  1. 三态输出：PASS / UNVERIFIED / FAIL —— 严禁把“没查到/被跳过/降级解析”报成 PASS；
  2. 三层独立交叉校验：static_pdsprj (+ static_asm) / netlist_sdf / dynamic_sim；
  3. 规则 ID 显式注册与跟踪：每条检查要么进入 checked_rules，要么带原因进入 skipped_rules；
  4. 结构化证据输出：每条 Finding 与每个 Layer 必须携带机器可复核的 evidence。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

SCHEMA_VERSION = "1.0.0"


class VerificationStatus(str, Enum):
    PASS = "PASS"
    UNVERIFIED = "UNVERIFIED"
    FAIL = "FAIL"


class Severity(str, Enum):
    ERROR = "ERROR"
    WARNING = "WARNING"
    INFO = "INFO"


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
        return {
            "schema_version": self.schema_version,
            "target": self.target,
            "status": self.overall_status,
            "static_status": self.scope_status(static_names) if static_names else VerificationStatus.UNVERIFIED.value,
            "unverified_layers": self.unverified_layers,
            "devices": list(self.devices),
            "checked_rules": self.checked_rules,
            "skipped_rules": self.skipped_rules,
            "findings": self.findings,
            "layers": {name: layer.to_dict() for name, layer in self.layers.items()},
            "quirks": self.quirks,
            "metadata": self.metadata,
        }

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)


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
    """将结构化报告渲染为清晰的人类可读文本（突出三态状态与未验证清单）。"""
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

    for lname, ldata in data["layers"].items():
        lines.append(f"\n[{ldata['status']:10s}] Layer: {lname} — {ldata['summary'] or 'completed'}")
        lines.append(f"  checked_rules ({len(ldata['checked_rules'])}): {', '.join(ldata['checked_rules']) or '(none)'}")
        if ldata["skipped_rules"]:
            lines.append(f"  skipped_rules ({len(ldata['skipped_rules'])}):")
            for s in ldata["skipped_rules"]:
                lines.append(f"    - {s['rule_id']}: {s['reason']}")
        if ldata["findings"]:
            for f in ldata["findings"]:
                lines.append(f"  [{f['severity']:7s}] ({f['rule_id']}) {f['target']}: {f['message']}")
        elif ldata["status"] == VerificationStatus.PASS.value:
            lines.append("  (0 错误，0 警告，本层规则全部实际执行)")

    if show_quirks and data["quirks"]:
        lines.append("\n--- 按需加载的关联芯片规则摘要 ---")
        for card in data["quirks"]:
            lines.append(f"=== [{card['device']}] {card['summary']} ({card.get('model_dll', '')}) ===")
            if card.get("required_properties"):
                lines.append("  必设属性:")
                for k, v in card["required_properties"].items():
                    lines.append(f"    - {k}: {v}")
            for q in card.get("quirks", []):
                lines.append(f"  [{q['severity']}] {q['id']}: {q['title']}")
                lines.append(f"          {q['detail']}")
    return "\n".join(lines)
