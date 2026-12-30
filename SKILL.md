---
name: proteus-vsm-kit
description: >
  AI-native Proteus 8 VSM workflow: progressive-disclosure chip quirk lookup,
  declarative native blue-bus schematic generation, and trustworthy three-state
  (PASS / UNVERIFIED / FAIL) three-layer verification (Static + Compiled SDF + Dynamic).
---

# Proteus VSM Kit — AI Agent Skill

Use this skill whenever designing, auditing, building, or debugging **Proteus 8**
(`.pdsprj`) schematics and microcontroller / microprocessor VSM simulations
(e.g., Intel 8086, 8255A, 8253A, 8259, 7SEG-MPX, ULN2003A, and extensible MCU families).

> Invoke via installed CLI `proteus-vsm ...` (or `python -m proteus_vsm_kit ...`).

## Mandatory Trustworthiness Rules (4 Iron Rules)

Never violate these rules when reporting status to the user:

1. **Three-State Honesty (`PASS` / `UNVERIFIED` / `FAIL`)**
   - Never claim a circuit "passes" or "runs" when a layer is `UNVERIFIED`.
   - Static linting alone (`proteus-vsm lint`) can at most certify `static_status == PASS`;
     `overall status` remains `UNVERIFIED` until both `netlist_sdf` and `dynamic_sim` are verified.
   - If `skipped_rules` is non-empty (e.g., partial graph decoding or stale SDF), explicitly
     report what was **not** verified.
2. **Three-Layer Cross-Verification**
   - **Layer 1 (Static)**: `proteus-vsm lint <proj.pdsprj> [--asm fw.asm] --json`
   - **Layer 2 (Real Compiled Netlist)**: `proteus-vsm sdf <file.SDF> --project <proj.pdsprj> --json`
     (always pass `--project` to reject stale `%TEMP%\LISA*.SDF` or cross-project leftovers).
   - **Layer 3 (Dynamic Behavior)**: verify via `MCPBRIDGE` probe assertions JSON (`--dynamic`)
     or multi-frame state delta (`--frames-dir`), then run the unified gate:
     `proteus-vsm verify <proj.pdsprj> --asm <fw.asm> --sdf <net.SDF> --dynamic <dyn.json> --json --strict`.
3. **Progressive Disclosure of Chip Quirks**
   - Before writing schematic code or firmware, query **only** the devices in your design:
     ```bash
     proteus-vsm quirks --json 8086 8255A 8259 7SEG-MPX6-CC
     ```
   - For chips not yet in `src/proteus_vsm_kit/knowledge/*.json`, probe local Proteus references without guessing:
     ```bash
     proteus-vsm samples --json <DEVICE_KEYWORD>
     proteus-vsm help --json <DEVICE_KEYWORD>
     ```
4. **Evidence-Based Reasoning**
   - Always pass `--json` when consuming tool output as an agent.
   - Cite concrete `evidence` fields (`wire_offset`, `bus_pin_connectivity`, `unknown_ranges`,
     `line`, `checked_rules`, `skipped_rules`) instead of opaque summary claims.

## Standard Workflow

0. **Check environment & engine patch status (once per session)**:
   ```bash
   proteus-vsm doctor --json
   ```
1. **Query device quirks or inspect an existing schematic context first**:
   ```bash
   proteus-vsm quirks 8086 8255A 8253A 8259 ULN2003A 7SEG-MPX6-CC
   proteus-vsm context path/to/existing.pdsprj --asm path/to/firmware.asm --json
   ```
2. **Build schematics declaratively with native blue bus**:
   - Prefer `proteus-vsm build` / `Circuit.add_bus_taps(...)` so multi-bit buses
     (`8086.AD[0..15]`, `8259.D[0..7]`) emit native `BUS WIRE` + `0x01` junctions with zero
     floating terminals:
     ```bash
     proteus-vsm build path/to/spec.json [out.pdsprj] --json
     ```
   - In offline/CI environments without local Proteus libraries, pass `--donor-project <ref.pdsprj>`.
3. **Run static lint before launching Proteus**:
   ```bash
   proteus-vsm lint path/to/project.pdsprj --asm path/to/firmware.asm --json --strict
   ```
   - Exit code `0`: static scope `PASS`
   - Exit code `1`: `FAIL` (fix every `ERROR` finding before simulation)
   - Exit code `2`: `UNVERIFIED` (inspect `skipped_rules` and `unknown_ranges`)
4. **Verify compiled SDF netlist & dynamic behavior (assertions / frames / sim log / waveform CSV)**:
   ```bash
   proteus-vsm verify path/to/project.pdsprj --asm path/to/firmware.asm --sdf path/to/LISA.SDF --dynamic path/to/assertions.json --sim-log path/to/sim.log --waveform-csv path/to/wave.csv --json --strict
   ```

## High-Priority Proteus 8.6 VSM Pitfalls (Quick Reference)

- **8086 (`i8086.DLL`)**: No `.HEX` (use `.COM`/`.BIN`/`.EXE`); set `DBG_MEM_SIZE=0x10000`;
  set `LOAD_SEG=0x0800` when 8259 is present; use `CPU 8086` + `ORG 0x0000` (no 80186 `shr reg, imm>1`);
  do not attach a power-on `C1` cap to `RESET` in Cheat mode.
- **8255A (`82XX.DLL`)**: Never write BSR commands (`D7=0`) to the control port — Proteus 8.6
  latches `bsr_mode=1` and permanently blocks subsequent Mode 0 reads/writes. Write `PC` directly.
- **ULN2003A + `7SEG-MPX*-CC`**: Always add `RESPACK-8` (10k) pull-ups to `VCC` on open-collector
  ULN2003A outputs and keep per-digit pulse width `> 1ms` (`TTRIGMIN=1ms`).
- **8259**: Tie `SP#/EN#` to `VCC` for single-chip master mode; set `TRACE_GENERAL=0` and
  `TRACE_COMMANDS=0` to avoid log-flood lag.
- **Hidden Power Pins**: Do not call `add_terminal` on hidden `VCC/VDD/GND` pins of
  `74LS373`, `74LS138`, `8255A`, `8253A`, `ULN2003A`.
