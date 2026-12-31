# Proteus AI / Programmable VSM Roadmap

**English** | [简体中文](ROADMAP.zh-CN.md)

This document tracks the dual-track architecture (**Track A: upstream engine PRs & fork** + **Track B: `proteus-vsm-kit`**), compliance boundaries, the four tool trustworthiness laws, and phased milestones.

---

## 1. Dual-Track Boundary & Compliance

| Track | Scope | Core Deliverables | Relationship to Upstream |
|---|---|---|---|
| **Track A (Upstream Engine)** | Low-level `.pdsprj` codec & Proteus 8.6 compatibility | 1. Proteus 8.6 (`FILEVER 814` / CDB v5 / `$MKRBUSNODE` / root `LIBRARY/` detection)<br>2. Native blue `BUS WIRE` + `0x01` junction codec & `Circuit.add_bus_taps()`<br>3. 10 offline synthetic byte-buffer unit tests | Submitted to `mahmoud-elghamry/proteus-mcp` (MIT) as Issue #2, PR #3 & PR #4; maintained live at `Yunmoli1/proteus-mcp@feat/proteus-8.6-bus-wire` until merged |
| **Track B (`proteus-vsm-kit`)** | Upper-layer VSM rules, verification & declarative builder | 1. Progressive-disclosure chip quirk cards (`knowledge/*.json`, 9 cards)<br>2. Three-state static & SDF verifier (`PASS` / `UNVERIFIED` / `FAIL`)<br>3. Declarative JSON netlist builder with native blue buses<br>4. EDAi-inspired `doctor` & `context`, local `SAMPLES/` & `HELP/*.chm` lookup, AI Agent `SKILL.md` | Standalone MIT package depending on `proteus-mcp`; preserves full upstream MIT attribution |

### Compliance Red Lines
1. Preserve upstream MIT `LICENSE` and `NOTICE.md` attribution for `mahmoud-elghamry/proteus-mcp` and `kudoumakoto6523-design/Proteus_automatic_package`.
2. **Never commit** proprietary Proteus binaries (`*.DLL`, `*.LIB`, `*.MDF`, `*.CHM`, `*.EXE`, `vsm.hpp`) or machine-specific `*.workspace` / `*.pdsbak` files.
3. Keep 0 personal usernames, absolute local paths, or private institutional files in public commits.

---

## 2. Four Tool Trustworthiness Iron Rules

1. **Three-State Output (`PASS` / `UNVERIFIED` / `FAIL`)**: Never report degraded parsing, unrecognized sheet bytes, missing `.asm`/`.SDF`/dynamic evidence, empty logs, or skipped checks as `PASS`.
2. **Three-Layer Independent Cross-Verification**: Static binary pointers, layout & assembly (Layer 1) + Fresh compiled Proteus `.SDF` netlist with `*PARTLIST` ownership check (Layer 2) + Dynamic assertions, multi-frame delta, simulation log & waveform CSV (Layer 3).
3. **Pass + Poison Regression Suite**: Every rule is backed by both verified pass fixtures and dynamically mutated poison fixtures in `pytest`.
4. **Structured Evidence (`--json`)**: Return auditable `evidence`, `checked_rules`, `skipped_rules`, and per-layer status instead of opaque summaries.

---

## 3. Phased Milestones

- **Phase 1 (Completed — v0.2.0 Core & CI)**:
  - Standard `src/proteus_vsm_kit/` wheel packaging with bundled `knowledge/`, `templates/`, and `gui_automation/`;
  - Three-state static auditor, anti-stale `.SDF` verifier, Layer 3 dynamic verifier (`--dynamic`, `--frames-dir`, `--sim-log`, `--waveform-csv`), unified 3-layer `verify` gate, `doctor`, and `context`;
  - Native blue-bus `netlist_builder` with offline `--donor-project` support;
  - GitHub Actions matrix CI (`ubuntu-latest` + `windows-latest`, Python 3.11 & 3.12) + bilingual docs & `SKILL.md`.
- **Phase 2 (Completed — Track A Fork/PRs, Live Captures & Multi-MCU Expansion)**:
  - Published Track A fork `Yunmoli1/proteus-mcp` and submitted upstream PR #3 (Proteus 8.6 compatibility) & PR #4 (native `BUS WIRE` + `add_bus_taps`), wired directly into `windows-latest` CI;
  - Captured and embedded authentic live Proteus 8.6 F12 simulation assets (`traffic_live.gif`, `traffic_live.png`, `organ_live.png`) side-by-side with programmatic vector previews;
  - Expanded to **9** chip cards (`8086`, `8255A`, `8253A`, `8259`, `7SEG-MPX`, `8051`, `AVR`, `STM32`, `LCD1602`) with machine-readable `evidence_level` / `applies_to_versions` metadata, **28 `.pdsprj` + 4 `.asm`** static rules, **8** core `.SDF` rules, reproducible SHA-256 `provenance` receipts (`result_sha256` + receipt integrity digest `receipt_sha256` via `--out`), self-diagnosing `doctor` capability matrix, **6** offline pass fixtures, and **67** offline `pytest` regression tests.
- **Phase 3 (Planned)**:
  - Switch `PROTEUS_MCP_SPEC` and installation docs back to official `proteus-mcp` once upstream PR #3/#4 are merged;
  - Full closed-loop Agent demo: natural-language spec → declarative blue-bus schematic → static + `.SDF` + `MCPBRIDGE` probe verification → automated self-repair;
  - Expand multi-MCU live-verified demo packs (e.g., runnable `8051 + LCD1602`, `ATmega328P`, and `STM32F103` firmware + captures) and optional PyPI release.
