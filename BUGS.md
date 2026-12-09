# Bug list

## Open

- **Kerning: "a" and "e" in "Teaching" run together.** (reported 2026-12-09)
  Likely cause: `ledsign.render_text` draws DejaVu Sans Bold at 14 px with
  anti-aliasing off. At that size the bold glyphs' side bearings round to 0 px,
  so neighbouring letters can touch. Options: add 1 px letter spacing (draw
  per character, which we already do, plus a spacing term), try a font
  designed for small pixel sizes, or render 1 px smaller.

## Fixed

- Schedule time fields lost focus after typing one digit (the table was rebuilt
  on every change). Fixed 2026-12-09.

## To verify on the real sign

- Panel size: a 96×16 test pattern was sent 2026-12-09 (white border plus 6 colour
  blocks); result not reported yet. If wrong, update `WIDTH`/`HEIGHT` in `ledsign.py`.
- Animation speed unit: previews assume ms per frame (`SPEED_MS` in `signd.py`).
- Maximum animation frames the sign can store (UI allows up to 120).
- Brightness command (`0x08`): never exercised.

## Parked

- AI-generated artwork for the sign: the generator struggled; revisit later.
  The prompt targets 960×160 pixel art (10× scale), using only the 8 pure colours on black.
