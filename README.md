<div align="center">

# `proteus-vsm-kit`

**Trustworthy AI-Native Proteus 8 VSM Toolkit**  
*Progressive-disclosure chip quirk cards · Three-state static & SDF verifier (`PASS` / `UNVERIFIED` / `FAIL`) · Declarative native blue-bus builder · 30 offline pass/poison tests*

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-15803D)](LICENSE)
[![Proteus 8.6 Verified](https://img.shields.io/badge/Proteus-8.6%20Verified-1D4ED8)](tests/fixtures/pass)
[![Offline Tests](https://img.shields.io/badge/offline%20pytest-30%20pass%20%2F%20poison-0F766E)](tests)
[![AI Agent Skill](https://img.shields.io/badge/AI%20Agent-SKILL.md%20ready-7C3AED)](SKILL.md)

**English** | [简体中文](README.zh-CN.md)

</div>

---

## Why `proteus-vsm-kit`?

When AI coding agents design and debug **Labcenter Proteus 8 VSM** circuits, two failure modes ruin productivity:
1. **Undocumented VSM model traps** (e.g., `i8086.DLL` silently rejecting `.HEX` or defaulting `DBG_MEM_SIZE=0x00000`; Proteus 8.6 `82XX.DLL` permanently locking Mode 0 after any 8255A BSR write; `ULN2003A` + `7SEG-MPX*-CC` ghosting every digit without a `RESPACK-8` pull-up).
2. **False-negative tooling ("silent PASS")**: an auditor that catches an exception, degrades parsing, skips topology checks, or reads a stale `%TEMP%\LISA*.SDF` from a previous run and still prints `[PASS]` actively misleads both the agent and the engineer.

`proteus-vsm-kit` sits as a lightweight, MIT-licensed upper-layer companion to [`mahmoud-elghamry/proteus-mcp`](https://github.com/mahmoud-elghamry/proteus-mcp) and enforces **four non-negotiable tool trustworthiness laws**:

| # | Iron Rule | How `proteus-vsm-kit` enforces it |
|---|---|---|
| **1** | **Three-State Honesty** (`PASS` / `UNVERIFIED` / `FAIL`) | Never reports degraded parsing, unrecognized sheet bytes, missing `.asm`/`.SDF`, or skipped rules as `PASS`. `--strict` exits `1` on `FAIL` and `2` on `UNVERIFIED`. |
| **2** | **Three-Layer Cross-Verification** | Independently validates **Layer 1** (binary `.pdsprj` pointers, layout geometry & `.asm`), **Layer 2** (compiled Proteus `.SDF` with freshness `mtime` + `*PARTLIST` ownership checks), and **Layer 3** (`MCPBRIDGE` assertions or multi-frame delta). |
| **3** | **Pass + Poison Regression Suite** | Every single rule is backed by both real verified pass projects and dynamically mutated poison fixtures in `pytest` (30 tests, 100% offline). |
| **4** | **Structured Evidence (`--json`)** | Every command outputs machine-auditable `checked_rules`, `skipped_rules`, `findings[].evidence` (`wire_offset`, pin coordinates, line numbers, net members), and per-layer status. |

---

## Architecture & Ecosystem Boundary

```mermaid
flowchart LR
    U["Human / AI Agent<br/>(loads SKILL.md)"] --> Q["On-Demand Quirks<br/>knowledge/*.json + SAMPLES / HELP"]
    U --> B["Declarative Netlist Builder<br/>JSON -> Native Blue BUS WIRE"]
    B --> E["proteus-mcp Engine (MIT Upstream)<br/>Binary .pdsprj Codec + Live MCP"]
    E --> L1["Layer 1: Static Audit<br/>15 .pdsprj + 4 .asm rules"]
    E --> L2["Layer 2: Compiled .SDF Netlist<br/>Freshness + Ownership + Bus Pins"]
    E --> L3["Layer 3: Dynamic Verification<br/>MCPBRIDGE Probes / Frame Delta"]
    L1 & L2 & L3 --> V{"Three-State Gate<br/>FAIL > UNVERIFIED > PASS"}
```

- **Low-level engine & MCP transport**: powered by [`proteus-mcp`](https://github.com/mahmoud-elghamry/proteus-mcp) (MIT) and [`proteus-automatic-api`](https://github.com/kudoumakoto6523-design/Proteus_automatic_package) (MIT). See [NOTICE.md](NOTICE.md).
- **Upper-layer VSM intelligence (`proteus-vsm-kit`)**: chip quirk cards, three-state auditor, anti-stale SDF verifier, declarative blue-bus netlist builder, and agent `SKILL.md`.

---

## Showcase: 3 Real 8086 Projects Verified Live in Proteus 8.6

All three complete Intel 8086 systems (schematic `.pdsprj` + NASM `.asm`) are included clean and scrubbed under [`tests/fixtures/pass/`](tests/fixtures/pass/) — serving simultaneously as **runnable open-source demos** and **end-to-end regression fixtures**.

> **Honesty note**: The previews below are vector SVGs rendered directly from the real binary `.pdsprj` coordinates, native blue `BUS WIRE`s, and `0x01` junction records via [`examples/render_preview_svg.py`](examples/render_preview_svg.py) (not Proteus GUI screenshots; live simulation captures can be dropped into [`docs/assets/`](docs/assets/README.md)).

### 1. Dual-Bus 8086 Traffic Light Controller (`8086 + 8259 + 8255A + 8253A + ULN2003A + 7SEG-MPX2-CC`)
- Files: [`Traffic_CLEAN.pdsprj`](tests/fixtures/pass/Traffic_CLEAN.pdsprj) · [`traffic.asm`](tests/fixtures/pass/traffic.asm)
- Highlights: **Dual native blue buses** (`8086.AD[0..15]` + `8259.D[0..7]`), 12 traffic LEDs, 2-digit multiplexed countdown display with `RESPACK-8` pull-up, 3 interactive mode buttons, **15/15 static `.pdsprj` rules `PASS` (0 errors, 0 warnings)** and **4/4 `.asm` rules `PASS`**.

![8086 Traffic Light Controller Schematic Preview](docs/assets/traffic_preview.svg)

### 2. Single-Bus 8086 Seven-Note Electronic Organ (`8086 + 8255A + 8253A + 7SEG + SOUNDER`)
- Files: [`Organ_CLEAN.pdsprj`](tests/fixtures/pass/Organ_CLEAN.pdsprj) · [`organ.asm`](tests/fixtures/pass/organ.asm)
- Highlights: **Native blue `BUS WIRE`** on `8086.AD[0..15]`, 8-button keyboard (`NOTE1..7` + `K_DEMO`), `8253A` square-wave audio generator driving `SOUNDER`, **15/15 static `.pdsprj` rules `PASS` (0 errors)** and **4/4 `.asm` rules `PASS`**.

![8086 Electronic Organ Schematic Preview](docs/assets/organ_preview.svg)

### 3. 8086 6-Digit Multiplexed Digital Clock (`8086 + 8259 + 8255A + 8253A + ULN2003A + 7SEG-MPX6-CC`)
- Files: [`Clock_CLEAN.pdsprj`](tests/fixtures/pass/Clock_CLEAN.pdsprj) · [`clock.asm`](tests/fixtures/pass/clock.asm)
- Highlights: Real-world Proteus 8.6 GUI-saved benchmark demonstrating **Iron Rule #1 in action**: contains two leftover manual-GUI `0x01` nodes (50 unrecognized bytes), so `vsm_advisor` refuses to print a deceptive `PASS`, transparently marks `static_pdsprj: UNVERIFIED` with exact byte offsets, while still running all remaining 14 rules (correctly merging case-insensitive `C1..C6`/`c1..c6` nets and surfacing a real `K1 STATE=1` warning).

![8086 Digital Clock Schematic Preview](docs/assets/clock_preview.svg)

---

## Verified Proteus 8.6 VSM Pitfalls Caught Automatically

All rules below were verified on live Proteus 8.6 simulations (and DLL inspection) and are enforced automatically by `vsm_advisor.py` + `sim_inspector.py`:

| Rule ID | Target | Severity | What it catches |
|---|---|---|---|
| `8086-no-hex` | `8086` (`i8086.DLL`) | `ERROR` | Rejects `.hex` firmware (only `.com` / `.bin` / `.exe` are supported) |
| `8086-dbg-mem` | `8086` | `ERROR` | Catches default `DBG_MEM_SIZE=0x00000` (must be `0x10000`) |
| `8086-load-seg` | `8086 + 8259` | `ERROR` | Prevents `LOAD_SEG=0x0000` from overwriting the `0000:0080H` IVT |
| `8086-wrong-org` / `8086-strict-isa` | `.asm` | `ERROR` | Blocks `ORG 0x0100` (Proteus starts `.COM` at `IP=0x0000`) and 80186 `shr reg, imm>1` |
| `8255-bsr-lockup-bug` | `8255A` (`82XX.DLL`) | `ERROR` | Catches BSR writes (`D7=0`) that permanently lock Mode 0 I/O in Proteus 8.6 |
| `uln2003-open-collector-ghosting` | `ULN2003A + 7SEG-MPX*-CC` | `ERROR` | Catches missing `RESPACK-8` pull-ups on open-collector digit drivers |
| `8259-sp-en-vcc` / `8259-trace-lag` | `8259` | `ERROR` / `WARN` | Catches `SP#/EN#` tied to `GND` (slave mode) and log-flooding `TRACE=3` |
| `unconnected-bus-pin` / `floating-terminal` | Binary DSN | `ERROR` | Inspects raw pin `wire_offset == 0` and orphaned `wire == 0` terminals |
| `layout-*` (4 rules) | Sheet Geometry | `WARN` | Detects A4 frame OOB terminals, wire/bus-through-terminal hits, label overlaps & symbol collisions |
| `sdf-freshness` / `sdf-project-match` | `.SDF` Netlist | `UNVERIFIED` / `ERROR` | Blocks stale `%TEMP%\LISA*.SDF` caches and cross-project mismatches |

---

## Quick Start

### 1. Zero-Dependency Offline Test Suite (No Proteus Install Needed)

```powershell
# Clone or enter proteus-vsm-kit (requires proteus-mcp engine in sibling folder or installed via pip)
python -m pytest tests -v

# Optional: editable install to register the `proteus-vsm` CLI
pip install -e .
```

### 2. Query Chip Quirks On Demand (Progressive Disclosure)

```powershell
python cli.py quirks 8086 8255A 8259 7SEG-MPX6-CC
python cli.py quirks --json 8086 8255A
```

### 3. Three-State Static Audit (`.pdsprj` + `.asm`)

```powershell
# Human-readable report
python cli.py lint tests/fixtures/pass/Traffic_CLEAN.pdsprj --asm tests/fixtures/pass/traffic.asm

# Structured JSON for AI agents + strict exit codes (0=PASS, 1=FAIL, 2=UNVERIFIED)
python cli.py lint tests/fixtures/pass/Traffic_CLEAN.pdsprj --asm tests/fixtures/pass/traffic.asm --json --strict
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
python cli.py build examples/netlist_demo.json

# Purely offline (e.g., CI) by reusing embedded device definitions from a donor project
python cli.py build examples/netlist_demo.json out.pdsprj --donor-project tests/fixtures/pass/Traffic_CLEAN.pdsprj --json
```

### 5. Full Three-Layer Verification (`Static + Real .SDF + Dynamic`)

```powershell
# Overall status becomes PASS only when all three layers pass with 0 errors and 0 skipped rules
python cli.py verify project.pdsprj --asm firmware.asm --sdf path/to/LISA.SDF --dynamic assertions.json --json --strict

# Standalone SDF check (always pass --project to verify freshness & partlist ownership)
python cli.py sdf path/to/LISA.SDF --project project.pdsprj --json --strict

# Live Windows Proteus window: trigger F12, capture frames, and validate only fresh post-trigger SDF
python cli.py run-f12 3000 --project project.pdsprj --asm firmware.asm
```

### 6. Local Proteus Reference Lookup (Extensible to 8051 / STM32 / AVR)

```powershell
python cli.py samples 7SEG-MPX
python cli.py help 8086
```

---

## Using with AI Coding Agents

Point your agent (Claude Code, Cursor, Codex, Antigravity, Gemini CLI) at [`SKILL.md`](SKILL.md). It teaches the agent to:
1. Query only the chips in the active circuit via `cli.py quirks --json` instead of stuffing prompts;
2. Build multi-bit buses via native `add_bus_taps` / `cli.py build`;
3. Treat `UNVERIFIED` honestly and run all three verification layers before declaring a simulation working.

---

## Repository Layout

```text
proteus-vsm-kit/
├── cli.py                  # Unified CLI (quirks | lint | verify | sdf | run-f12 | build | samples | help)
├── verification.py         # Three-state data model (PASS / UNVERIFIED / FAIL) & JSON/text formatters
├── vsm_advisor.py          # Progressive quirk lookup + 15+4 static rules + SAMPLES/HELP search
├── sim_inspector.py        # Anti-stale SDF verifier + dynamic frame/assertion checker + 3-layer verify
├── netlist_builder.py      # Declarative JSON netlist -> native blue-bus .pdsprj + automatic audit
├── config.py               # Offline engine discovery + optional local Proteus 8 path detection
├── knowledge/              # Chip VSM rule cards (8086, 8255A, 8253A, 8259, 7SEG-MPX)
├── templates/              # Minimal blank Proteus 8.6 template (base_8086_template.pdsprj)
├── examples/               # Netlist demo, SVG preview renderer, library search & 3-project generator
├── gui_automation/         # Windows PowerShell 5.1 Win32 / DPI / WinRT OCR automation scripts
├── docs/assets/            # Vector schematic previews & gallery notes
├── tests/                  # 30 offline pass/poison pytest tests + 3 verified 8086 fixtures
├── SKILL.md                # AI Agent progressive-disclosure skill
├── pyproject.toml          # PEP 621 package & CLI entrypoints
└── LICENSE / NOTICE.md     # MIT License & upstream attribution / commercial compliance notice
```

---

## Compliance & Attribution

- Licensed under the **MIT License** ([LICENSE](LICENSE)).
- Upstream low-level engine credit: [`mahmoud-elghamry/proteus-mcp`](https://github.com/mahmoud-elghamry/proteus-mcp) (MIT) and [`kudoumakoto6523-design/Proteus_automatic_package`](https://github.com/kudoumakoto6523-design/Proteus_automatic_package) (MIT) — see [NOTICE.md](NOTICE.md).
- **Zero proprietary Proteus files** (`*.DLL`, `*.LIB`, `*.MDF`, `*.CHM`, `*.EXE`, `vsm.hpp`) or machine-specific `*.workspace` / `*.pdsbak` files are distributed in this repository. Users must supply their own legally licensed Proteus 8 installation for live simulation and device library import.
