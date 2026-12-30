# Visual Assets & Live Simulation Gallery

## Authentic Live Proteus 8.6 Simulation Captures (`*_live.png` / `*_live.gif`)

Captured directly from live F12 simulations inside **Proteus 8.6 Professional** on the code-generated `.pdsprj` projects in `tests/fixtures/pass/` (zero manual wiring edits after code generation; cropped strictly to the ISIS schematic canvas with zero window chrome or file paths):

- `traffic_live.gif` (~267 KB): Live 6-frame capture of `Traffic_CLEAN.pdsprj` showing the green → yellow (`02 → 01`) → red/green (`30 → 29 → 28`) countdown and 12-LED phase transition with zero-ghosting `7SEG-MPX2-CC` + `ULN2003A` + `RESPACK-8`.
- `traffic_live.png`: High-resolution static frame (`28`, NS red + EW green, dual native blue `BUS WIRE`s + live logic dots).
- `organ_live.png`: High-resolution live capture of `Organ_CLEAN.pdsprj` (`7SEG-COM-CAT-GRN` displaying ready `0`, native blue `BUS WIRE`, 8-key matrix, `SOUNDER`).

## Programmatic Vector Schematic Previews (`*_preview.svg`)

The three SVG files in this directory are **programmatically rendered directly from the real binary geometry** of the verified `.pdsprj` files via [`examples/render_preview_svg.py`](../../examples/render_preview_svg.py):

- `traffic_preview.svg` ← `tests/fixtures/pass/Traffic_CLEAN.pdsprj`
- `organ_preview.svg` ← `tests/fixtures/pass/Organ_CLEAN.pdsprj`
- `clock_preview.svg` ← `tests/fixtures/pass/Clock_CLEAN.pdsprj`
