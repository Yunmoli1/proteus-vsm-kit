# Proteus AI / Programmable VSM Roadmap

**English** | [简体中文](ROADMAP.zh-CN.md)

This document tracks the dual-track architecture (**Track A: upstream engine PRs** + **Track B: `proteus-vsm-kit`**), compliance boundaries, verified Proteus 8.6 VSM pitfalls, and phased milestones.

---

## 1. Dual-Track Boundary & Compliance

| Track | Scope | Core Deliverables | Relationship to Upstream |
|---|---|---|---|
| **Track A (Upstream Engine)** | Low-level `.pdsprj` codec & Proteus 8.6 compatibility | 1. Proteus 8.6 (`FILEVER 814` / CDB v5 / `$MKRBUSNODE` / root `LIBRARY/` detection)<br>2. Native blue `BUS WIRE` + `0x01` junction codec & `Circuit.add_bus_taps()`<br>3. Offline synthetic byte-buffer unit tests | Contributed back to `mahmoud-elghamry/proteus-mcp` (MIT); maintained in a clean fork branch until merged |
| **Track B (`proteus-vsm-kit`)** | Upper-layer VSM rules, verification & declarative builder | 1. Progressive-disclosure chip quirk cards (`knowledge/*.json`)<br>2. Three-state static & SDF verifier (`PASS` / `UNVERIFIED` / `FAIL`)<br>3. Declarative JSON netlist builder with native blue buses<br>4. Local `SAMPLES/` & `HELP/*.chm` lookup + AI Agent `SKILL.md` | Standalone MIT package depending on `proteus-mcp`; preserves full upstream MIT attribution |

### Compliance Red Lines
1. Preserve upstream MIT `LICENSE` and `NOTICE.md` attribution for `mahmoud-elghamry/proteus-mcp` and `kudoumakoto6523-design/Proteus_automatic_package`.
2. **Never commit** proprietary Proteus binaries (`*.DLL`, `*.LIB`, `*.MDF`, `*.CHM`, `*.EXE`, `vsm.hpp`) or machine-specific `*.workspace` / `*.pdsbak` files.
3. Keep 0 personal usernames, absolute local paths, or private institutional files in public commits.

---

## 2. Four Tool Trustworthiness Iron Rules

1. **Three-State Output (`PASS` / `UNVERIFIED` / `FAIL`)**: Never report degraded parsing, unrecognized sheet bytes, missing `.asm`/`.SDF`, or skipped checks as `PASS`.
2. **Three-Layer Independent Cross-Verification**: Static binary pointers & assembly (Layer 1) + Fresh compiled Proteus `.SDF` netlist with ownership check (Layer 2) + Dynamic simulation assertions or multi-frame delta (Layer 3).
3. **Pass + Poison Regression Suite**: Every rule is backed by both real verified pass projects and dynamically mutated poison fixtures in `pytest`.
4. **Structured Evidence (`--json`)**: Return auditable `evidence`, `checked_rules`, `skipped_rules`, and per-layer status instead of opaque summaries.

---

## 3. Phased Milestones

- **Phase 1 (Completed — v0.2.0)**:
  - Standard `src/proteus_vsm_kit/` wheel packaging with bundled `knowledge/`, `templates/`, and `gui_automation/`;
  - 15 `.pdsprj` + 4 `.asm` static rules, anti-stale `.SDF` verifier, dynamic checker, and unified 3-layer `verify` gate;
  - Native blue-bus `netlist_builder` + offline `--donor-project` support;
  - 30+ offline pass/poison `pytest` regression tests + GitHub Actions CI + bilingual docs & `SKILL.md`.
- **Phase 2 (In Progress)**:
  - Publish clean Track A fork / PR #1 (Proteus 8.6) & PR #2 (native `BUS WIRE`) and wire CI to run full `.pdsprj` engine tests on `windows-latest`;
  - Add real Proteus 8.6 live simulation screenshots/GIFs to `docs/assets/`.
- **Phase 3 (Planned)**:
  - Expand `knowledge/*.json` and static/SDF rules beyond Intel 8086 to **8051 (AT89C51)**, **AVR (ATmega328P)**, **STM32**, and **LCD1602**;
  - Full closed-loop demo: natural-language spec → declarative blue-bus schematic → static + SDF + `MCPBRIDGE` verification → automated self-repair.
