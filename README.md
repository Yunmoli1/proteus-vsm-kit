<div align="center">

# `proteus-vsm-kit`

**Trustworthy AI-Native Proteus 8 VSM Toolkit**  
*Progressive-disclosure chip quirk cards · Three-state static & SDF verifier (`PASS` / `UNVERIFIED` / `FAIL`) · Declarative native blue-bus builder · Offline pass/poison test suite*

[![CI](https://github.com/Yunmoli1/proteus-vsm-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/Yunmoli1/proteus-vsm-kit/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-15803D)](LICENSE)
[![Proteus 8.6 Verified](https://img.shields.io/badge/Proteus-8.6%20Verified-1D4ED8)](tests/fixtures/pass)
[![AI Agent Skill](https://img.shields.io/badge/AI%20Agent-SKILL.md%20ready-7C3AED)](SKILL.md)

**English** | [简体中文](README.zh-CN.md) · [Roadmap](docs/ROADMAP.md)

</div>

---

## Why `proteus-vsm-kit`?

When AI coding agents design and debug **Labcenter Proteus 8 VSM** circuits, two failure modes ruin productivity:
1. **Undocumented VSM model traps** (e.g., `i8086.DLL` silently rejecting `.HEX` or defaulting `DBG_MEM_SIZE=0x00000`; Proteus 8.6 `82XX.DLL` permanently locking Mode 0 after any 8255A BSR write; `ULN2003A` + `7SEG-MPX*-CC` ghosting every digit without a `RESPACK-8` pull-up).
2. **False-negative tooling ("silent PASS")**: an auditor that catches an exception, degrades parsing, skips topology checks, or reads a stale `%TEMP%\LISA*.SDF` from a previous run and still prints `[PASS]` actively misleads both the agent and the engineer.

`proteus-vsm-kit` is a lightweight, MIT-licensed upper-layer companion to [`mahmoud-elghamry/proteus-mcp`](https://github.com/mahmoud-elghamry/proteus-mcp) that enforces **four non-negotiable tool trustworthiness laws**:

| # | Iron Rule | How `proteus-vsm-kit` enforces it |
|---|---|---|
| **1** | **Three-State Honesty** (`PASS` / `UNVERIFIED` / `FAIL`) | Never reports degraded parsing, unrecognized sheet bytes, missing `.asm`/`.SDF`, or skipped rules as `PASS`. `--strict` exits `1` on `FAIL` and `2` on `UNVERIFIED`. |
| **2** | **Three-Layer Cross-Verification** | Independently validates **Layer 1** (binary `.pdsprj` pointers, layout geometry & `.asm`), **Layer 2** (compiled Proteus `.SDF` with freshness `mtime` + `*PARTLIST` ownership checks), and **Layer 3** (`MCPBRIDGE` assertions or multi-frame delta). |
| **3** | **Pass + Poison Regression Suite** | Every single rule is backed by both real verified pass projects and dynamically mutated poison fixtures in `pytest` (100% offline). |
| **4** | **Structured & Reproducible Evidence (`--json` / `--out`)** | Every finding attaches machine-readable `rule_meta` (`evidence_level`, `applies_to_versions`, `verified_versions`, `verification_env`) and every report includes a `provenance` block with SHA-256 input manifests (`.pdsprj`/`.asm`/`.SDF`/`.png`/`.bmp`/logs/CSVs), mtime-independent `result_sha256`, and a full receipt integrity digest (`receipt_sha256`). |

---

## Architecture & Ecosystem Boundary

```mermaid
flowchart LR
    U["Human / AI Agent<br/>(loads SKILL.md)"] --> Q["On-Demand Quirks<br/>knowledge/*.json + SAMPLES / HELP"]
    U --> B["Declarative Netlist Builder<br/>JSON -> Native Blue BUS WIRE"]
    B --> E["proteus-mcp Engine (MIT Upstream)<br/>Binary .pdsprj Codec + Live MCP"]
    E --> L1["Layer 1: Static Audit<br/>28 .pdsprj + 4 .asm rules"]
    E --> L2["Layer 2: Compiled .SDF Netlist<br/>Freshness + Ownership + Bus Pins"]
    E --> L3["Layer 3: Dynamic Verification<br/>MCPBRIDGE Probes / Frame Delta"]
    L1 & L2 & L3 --> V{"Three-State Gate<br/>FAIL > UNVERIFIED > PASS"}
```

- **Low-level engine & MCP transport**: powered by [`proteus-mcp`](https://github.com/mahmoud-elghamry/proteus-mcp) (MIT) and [`proteus-automatic-api`](https://github.com/kudoumakoto6523-design/Proteus_automatic_package) (MIT). See [NOTICE.md](NOTICE.md).
- **Upper-layer VSM intelligence (`proteus-vsm-kit`)**: chip quirk cards, three-state auditor, anti-stale SDF verifier, declarative blue-bus netlist builder, and agent `SKILL.md`.

---

## Showcase: 3 Real 8086 Projects Verified Live in Proteus 8.6

All three complete Intel 8086 systems (schematic `.pdsprj` + NASM `.asm`) — plus clean offline regression fixtures for `80C51 + LM016L`, `ATMEGA328P`, and `STM32F103R6` — are included scrubbed under [`tests/fixtures/pass/`](tests/fixtures/pass/), serving simultaneously as **runnable open-source demos** and **end-to-end regression fixtures**.

> **Honesty note**: Left-side SVGs are programmatically rendered directly from binary `.pdsprj` coordinates via [`examples/render_preview_svg.py`](examples/render_preview_svg.py); right-side PNG/GIF captures are **authentic live F12 simulations recorded directly inside Proteus 8.6 Professional** (cropped strictly to the ISIS schematic canvas, zero manual wire edits after code generation).

### 1. Dual-Bus 8086 Traffic Light Controller (`8086 + 8259 + 8255A + 8253A + ULN2003A + 7SEG-MPX2-CC`)
- Files: [`Traffic_CLEAN.pdsprj`](tests/fixtures/pass/Traffic_CLEAN.pdsprj) · [`traffic.asm`](tests/fixtures/pass/traffic.asm) · [High-res live PNG](docs/assets/traffic_live.png)
- Highlights: **Dual native blue buses** (`8086.AD[0..15]` + `8259.D[0..7]`), 12 traffic LEDs, 2-digit multiplexed countdown display with `RESPACK-8` pull-up, 3 interactive mode buttons, **28/28 static `.pdsprj` rules `PASS` (0 errors, 0 warnings)** and **4/4 `.asm` rules `PASS`**.

| Programmatic Binary Preview (`traffic_preview.svg`) | Live Proteus 8.6 F12 Simulation (`02 → 01 → 30 → 29 → 28`, Green → Yellow → Red) |
| :---: | :---: |
| ![8086 Traffic Light Schematic Preview](docs/assets/traffic_preview.svg) | ![8086 Traffic Light Live Proteus 8.6 Simulation](docs/assets/traffic_live.gif) |

### 2. Single-Bus 8086 Seven-Note Electronic Organ (`8086 + 8255A + 8253A + 7SEG + SOUNDER`)
- Files: [`Organ_CLEAN.pdsprj`](tests/fixtures/pass/Organ_CLEAN.pdsprj) · [`organ.asm`](tests/fixtures/pass/organ.asm)
- Highlights: **Native blue `BUS WIRE`** on `8086.AD[0..15]`, 8-button keyboard (`NOTE1..7` + `K_DEMO`), `8253A` square-wave audio generator driving `SOUNDER`, **28/28 static `.pdsprj` rules `PASS` (0 errors)** and **4/4 `.asm` rules `PASS`**.

| Programmatic Binary Preview (`organ_preview.svg`) | Live Proteus 8.6 F12 Simulation (`7SEG-COM-CAT-GRN` + Live Logic Dots) |
| :---: | :---: |
| ![8086 Electronic Organ Schematic Preview](docs/assets/organ_preview.svg) | ![8086 Electronic Organ Live Proteus 8.6 Simulation](docs/assets/organ_live.png) |

### 3. 8086 6-Digit Multiplexed Digital Clock (`8086 + 8259 + 8255A + 8253A + ULN2003A + 7SEG-MPX6-CC`)
- Files: [`Clock_CLEAN.pdsprj`](tests/fixtures/pass/Clock_CLEAN.pdsprj) · [`clock.asm`](tests/fixtures/pass/clock.asm)
- Highlights: Real-world Proteus 8.6 GUI-saved benchmark demonstrating **Iron Rule #1 in action**: contains two leftover manual-GUI `0x01` nodes (50 unrecognized bytes), so `vsm_advisor` refuses to print a deceptive `PASS`, transparently marks `static_pdsprj: UNVERIFIED` with exact byte offsets, while still running all remaining 27 rules (correctly merging case-insensitive `C1..C6`/`c1..c6` nets and surfacing a real `K1 STATE=1` warning).

![8086 Digital Clock Schematic Preview](docs/assets/clock_preview.svg)

---

## Proteus 8 VSM Pitfalls Caught Automatically (9 Chip Cards · 28 + 4 Static Rules)

> *Verification scope*: Intel 8086, 8255A, 8253A, 8259, and `ULN2003A + 7SEG-MPX` rules are empirically verified live in Proteus 8.6 F12 simulations; `8051`, `AVR`, `STM32`, and `LCD1602` rules are derived from Proteus 8.6 library pinouts/defaults and backed by offline pass/poison fixtures.

| Rule ID | Target | Severity | What it catches |
|---|---|---|---|
| `8086-no-hex` / `8086-dbg-mem` / `8086-load-seg` | `8086` (`i8086.DLL`) | `ERROR` | Rejects `.hex`, default `DBG_MEM_SIZE=0x00000`, and `LOAD_SEG=0x0000` IVT collision with 8259 |
| `8086-wrong-org` / `8086-strict-isa` | `.asm` | `ERROR` | Blocks `ORG 0x0100` (Proteus starts `.COM` at `IP=0x0000`) and 80186 `shr reg, imm>1` |
| `8255-bsr-lockup-bug` | `8255A` (`82XX.DLL`) | `ERROR` | Catches BSR writes (`D7=0`) that permanently lock Mode 0 I/O in Proteus 8.6 |
| `uln2003-open-collector-ghosting` | `ULN2003A + 7SEG-MPX*-CC` | `ERROR` | Catches missing `RESPACK-8` pull-ups on open-collector digit drivers |
| `8259-sp-en-vcc` / `8259-trace-lag` | `8259` | `ERROR` / `WARN` | Catches `SP#/EN#` tied to `GND` (slave mode) and log-flooding `TRACE=3` |
| `8051-ea-vpp-gnd` / `8051-reset-stuck-high` / `8051-p0-open-drain` | `8051` (`MCS8051.DLL`) | `ERROR` / `WARN` | Catches `$EA$` grounded without external ROM, active-HIGH `RST` shorted to `VCC`, and open-drain `P0` missing pull-ups |
| `avr-clkdiv8-active` / `avr-wdton-active` / `avr-reset-stuck-low` | `AVR` (`AVR2.DLL`) | `WARN` / `ERROR` | Catches factory-default `CLKDIV8=0` (silent 8x slow clock), `WDTON=0`, and active-LOW `RESET` shorted to `GND` |
| `stm32-no-raw-bin` / `stm32-boot0-high` / `stm32-nrst-stuck-low` | `STM32` (`CM3_STM32*.MDF`) | `ERROR` | Rejects raw `.bin` without `0x08000000` base, `BOOT0` tied to `VDD`, and `NRST` shorted to `GND` |
| `lcd1602-rw-floating` / `lcd1602-control-unconnected` / `lcd1602-data-bus-invalid` / `lcd1602-vee-shorted-vdd` | `LCD1602` (`LCDALPHA.DLL`) | `ERROR` / `WARN` | Catches floating `RW`, disconnected `RS`/`E`, wrong 4-bit `D0..D3` nibble wiring, `VEE` shorted to `VDD`, and `busy` log warnings (via `--sim-log`) |
| `unconnected-bus-pin` / `floating-terminal` | Binary DSN | `ERROR` | Inspects raw pin `wire_offset == 0` and orphaned `wire == 0` terminals |
| `layout-*` (4 rules) | Sheet Geometry | `WARN` | Detects A4 frame OOB terminals, wire/bus-through-terminal hits, label overlaps & symbol collisions |
| `sdf-freshness` / `sdf-project-match` / `sdf-*` | `.SDF` Netlist | `UNVERIFIED` / `ERROR` | Blocks stale `%TEMP%\LISA*.SDF` caches, cross-project mismatches, and verifies 8086/AVR/STM32 compiled netlists |

---

## Installation & Quick Start

### 1. Install `proteus-vsm-kit` & Run Environment Doctor

`proteus-vsm-kit` uses a clean `src/` package layout and bundles `knowledge/*.json`, `templates/base_8086_template.pdsprj`, and `gui_automation/*.ps1` directly inside the wheel (zero top-level `cli`/`config` namespace pollution):

```powershell
# Standard non-editable install (or `-e .` for development)
pip install .

# Check wheel resources, proteus-mcp 8.6 / BUS WIRE patch status, and optional local Proteus paths
proteus-vsm doctor --json

# Verify the CLI and bundled resources work from any directory
proteus-vsm quirks --json 8086 8255A
# Or run via module entrypoint:
python -m proteus_vsm_kit quirks 8086 8255A
```

> **Compatibility & Feature Matrix** (`proteus-vsm doctor --json` also reports your live `capabilities` and copy-pasteable `remediation` commands):
>
> | Setup Tier | OS | `quirks` / `.asm` lint / standalone `.SDF` / L3 dynamic (`--sim-log`, `--waveform-csv`) | Binary `.pdsprj` lint (8.13+) | Binary `.pdsprj` lint (8.6 `FILEVER 814`) & native blue `BUS WIRE` (`build --donor-project`) | Local `SAMPLES` / `HELP` / `LIBRARY` import / `run-f12` |
> |---|---|---:|---:|---:|---:|
> | **Pure Python (`pip install .`)** | Linux / macOS / Windows | ✅ | — | — | — |
> | **+ Official `proteus-mcp>=0.2.0`** | Windows | ✅ | ✅ | — | Optional (`PROTEUS_HOME`) |
> | **+ Patched Fork (`Yunmoli1/proteus-mcp@feat/proteus-8.6-bus-wire`)** | Windows | ✅ | ✅ | ✅ | Optional (`PROTEUS_HOME`) |
> | **+ Local Proteus 8 Professional (`PROTEUS_HOME`)** | Windows | ✅ | ✅ | ✅ | ✅ |
>
> **Install patched `proteus-mcp` fork** (recommended on Windows until upstream PR #3/#4 — [issue #2](https://github.com/mahmoud-elghamry/proteus-mcp/issues/2) — are merged):
> ```powershell
> # Option A: install from the public patched fork branch
> pip install --no-deps "git+https://github.com/Yunmoli1/proteus-mcp.git@feat/proteus-8.6-bus-wire"
>
> # Option B: point to a local patched checkout without pip-installing it
> set PROTEUS_MCP_SRC=E:\path\to\proteus-mcp\src
> ```

### 2. Run the Offline Test Suite

```powershell
# Cross-platform pure-Python & wheel-resource tests (works on Linux & Windows)
python -m pytest -m "not needs_engine" -v

# Complete pass + poison regression suite (with patched proteus-mcp on Windows)
python -m pytest -v
```

### 3. Three-State Static Audit (`.pdsprj` + `.asm`)

```powershell
# Human-readable report
proteus-vsm lint tests/fixtures/pass/Traffic_CLEAN.pdsprj --asm tests/fixtures/pass/traffic.asm

# Structured JSON for AI agents + strict exit codes (0=static PASS, 1=FAIL, 2=static UNVERIFIED)
proteus-vsm lint tests/fixtures/pass/Traffic_CLEAN.pdsprj --asm tests/fixtures/pass/traffic.asm --json --strict
```

Example JSON excerpt from `lint --json`:
```json
{
  "schema_version": "1.0.0",
  "target": "Traffic_CLEAN.pdsprj",
  "status": "UNVERIFIED",
  "static_status": "PASS",
  "unverified_layers": ["netlist_sdf", "dynamic_sim"],
  "checked_rules": ["pdsprj-graph-completeness", "8086-no-hex", "unconnected-bus-pin", "..."],
  "skipped_rules": [
    {"rule_id": "sdf-netlist-verification", "layer": "netlist_sdf", "reason": "No compiled Proteus .SDF netlist was verified in lint-only mode..."},
    {"rule_id": "dynamic-simulation-verification", "layer": "dynamic_sim", "reason": "No dynamic simulation frames or MCPBRIDGE probe assertions were verified."}
  ]
}
```

### 4. Declarative JSON Netlist -> Native Blue-Bus `.pdsprj`

```powershell
# With a local Proteus 8 installation (imports devices from LIBRARY/*.LIB)
proteus-vsm build examples/netlist_demo.json

# Purely offline (e.g., CI) by reusing embedded device definitions from a donor project
proteus-vsm build examples/netlist_demo.json out.pdsprj --donor-project tests/fixtures/pass/Traffic_CLEAN.pdsprj --json
```

### 5. Full Three-Layer Verification & Reproducible Receipts (`Static + Real .SDF + Dynamic`)

```powershell
# Overall status becomes PASS only when all three layers pass with 0 errors and 0 skipped rules
# (a clean --sim-log alone marks execution_log_clean=true and stays UNVERIFIED until paired with assertions/frames/waveform);
# --out writes a reproducible JSON receipt (SHA-256 of every input + mtime-independent result_sha256 + receipt integrity digest receipt_sha256 + rule_meta)
proteus-vsm verify project.pdsprj --asm firmware.asm --sdf path/to/LISA.SDF --dynamic assertions.json --sim-log sim.log --waveform-csv wave.csv --out verification_receipt.json --json --strict

# Export a compact, model-agnostic circuit context snapshot (parts, merged nets, bus pins, audit & quirks) for any LLM/Agent
proteus-vsm context project.pdsprj --asm firmware.asm --sdf path/to/LISA.SDF --out context_snapshot.json --json

# Standalone SDF check (always pass --project to verify freshness & partlist ownership)
proteus-vsm sdf path/to/LISA.SDF --project project.pdsprj --out sdf_receipt.json --json --strict

# Live Windows Proteus window: trigger F12, capture frames, and validate only fresh post-trigger SDF
proteus-vsm run-f12 3000 --project project.pdsprj --asm firmware.asm --out live_receipt.json
```

### 6. Local Proteus Reference Lookup (Extensible to 8051 / STM32 / AVR)

```powershell
proteus-vsm samples 7SEG-MPX
proteus-vsm help 8086
```

---

## Using with AI Coding Agents

Point your agent (Claude Code, Cursor, Codex, Antigravity, Gemini CLI) at [`SKILL.md`](SKILL.md). It teaches the agent to:
1. Query only the chips in the active circuit via `proteus-vsm quirks --json` instead of stuffing prompts;
2. Build multi-bit buses via native `add_bus_taps` / `proteus-vsm build`;
3. Treat `UNVERIFIED` honestly and run all three verification layers before declaring a simulation working.

---

## Repository Layout

```text
proteus-vsm-kit/
├── .github/workflows/ci.yml        # Cross-platform wheel install smoke + offline pytest CI
├── pyproject.toml                  # PEP 621 src-layout package + bundled package-data
├── SKILL.md                        # AI Agent progressive-disclosure skill
├── LICENSE / NOTICE.md             # MIT License & upstream attribution / compliance notice
├── docs/
│   ├── ROADMAP.md / ROADMAP.zh-CN.md
│   └── assets/                     # Vector schematic previews & live gallery guide
├── src/proteus_vsm_kit/
│   ├── __init__.py / __main__.py   # Package metadata & `python -m proteus_vsm_kit`
│   ├── cli.py                      # Unified CLI (`proteus-vsm`)
│   ├── config.py                   # Wheel-safe resource paths + engine/Proteus discovery
│   ├── context_export.py           # Environment doctor + LLM/Agent circuit context snapshot
│   ├── verification.py             # Three-state data model (PASS / UNVERIFIED / FAIL)
│   ├── vsm_advisor.py              # Progressive quirk lookup + 28+4 static rules + SAMPLES/HELP
│   ├── sim_inspector.py            # Anti-stale SDF verifier + dynamic checker + 3-layer verify
│   ├── netlist_builder.py          # Declarative JSON netlist -> native blue-bus .pdsprj
│   ├── knowledge/                  # Bundled chip VSM rule cards (8086/8255A/8253A/8259/7SEG/8051/AVR/STM32/LCD1602)
│   ├── templates/                  # Bundled blank Proteus 8.6 template (.pdsprj)
│   └── gui_automation/             # Bundled Windows PowerShell 5.1 Win32/DPI/OCR scripts
├── examples/                       # Netlist demo, SVG preview renderer & 3-project generator
└── tests/                          # 65 offline pass/poison tests + 6 pass fixtures (3x 8086 + 8051/AVR/STM32)
```

---

## Comparison with Proteus 9 Official AI (EDAi / ProPilot / ProTutor)

Labcenter Electronics introduced native embedded AI (**EDAi** / **ProPilot** / **ProTutor**) starting in **Proteus 9 (9.1 / 9.2)**. We intentionally position `proteus-vsm-kit` as a **complementary, deterministic layer** rather than a replacement:

- **Deterministic Verification Guardrails vs. Conversational IDE Assistant**: ProPilot lives inside the commercial Proteus 9 GUI as an interactive LLM side-panel; `proteus-vsm-kit` is an open-source, headless **linter + anti-stale `.SDF` verifier + waveform/log checker + CI gate** (closer to `eslint` + `pytest` for EDA). The stronger LLMs get, the more critical deterministic `PASS / UNVERIFIED / FAIL` guardrails become to prevent hallucinated passes.
- **Proteus 8 Installed Base & External Coding Agents**: Many university labs and learners still run **Proteus 8 (8.6 / 8.13 / 8.16)** and work across Git, NASM/GCC, Python, and schematics inside external agents (Claude Code, Cursor, Codex, Antigravity). `proteus-vsm context` exports an EDAi-style structured schematic snapshot to *any* external agent or local model, while `proteus-vsm build` enables version-controlled **Schematic-as-Code**.
- **Empirically Verified VSM Model Bug Cards**: Captures real-world Proteus VSM DLL quirks (such as the Proteus 8.6 `82XX.DLL` 8255A BSR lockup bug and `ULN2003A` + `LEDMPX.DLL` high-Z ghosting) as executable rules backed by pass/poison tests.

---

## Compliance & Attribution

- Licensed under the **MIT License** ([LICENSE](LICENSE)).
- Upstream low-level engine credit: [`mahmoud-elghamry/proteus-mcp`](https://github.com/mahmoud-elghamry/proteus-mcp) (MIT) and [`kudoumakoto6523-design/Proteus_automatic_package`](https://github.com/kudoumakoto6523-design/Proteus_automatic_package) (MIT) — see [NOTICE.md](NOTICE.md).
- **Zero proprietary Proteus files** (`*.DLL`, `*.LIB`, `*.MDF`, `*.CHM`, `*.EXE`, `vsm.hpp`) or machine-specific `*.workspace` / `*.pdsbak` files are distributed in this repository. Users must supply their own legally licensed Proteus 8 installation for live simulation and device library import.
