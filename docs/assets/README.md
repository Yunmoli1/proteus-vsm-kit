# Visual Assets & Live Simulation Gallery

## Included Vector Schematic Previews (`*_preview.svg`)

The three SVG files in this directory are **programmatically rendered directly from the real binary geometry** of the verified `.pdsprj` files in `tests/fixtures/pass/` via [`examples/render_preview_svg.py`](../../examples/render_preview_svg.py):

- `traffic_preview.svg` ← `tests/fixtures/pass/Traffic_CLEAN.pdsprj` (dual native blue `BUS WIRE`s on `8086.AD[0..15]` and `8259.D[0..7]`)
- `organ_preview.svg` ← `tests/fixtures/pass/Organ_CLEAN.pdsprj` (single native blue `BUS WIRE` + 8-key matrix + `SOUNDER` + `7SEG`)
- `clock_preview.svg` ← `tests/fixtures/pass/Clock_CLEAN.pdsprj` (6-digit multiplexed `7SEG-MPX6-CC` + `ULN2003A` + `RESPACK-8` pull-up + `8259`)

> These vector previews faithfully reflect exact `.pdsprj` coordinates, native blue bus wires, `0x01` junction dots, and static audit badges — they are **not** Proteus GUI screenshots.

## Adding Live Proteus 8.6 Simulation Screenshots / GIFs

When capturing live simulation screenshots or animated GIFs in Proteus 8.6 (e.g., via `gui_automation/shot3.ps1` or `pds_frames.ps1`), place them in this folder using clean English filenames (such as `traffic_live.png`, `organ_live.png`, `clock_live.png`, `demo.gif`) and link them in the Showcase section of `README.md` / `README.zh-CN.md`. Avoid committing any personal desktop or window title bar paths.
