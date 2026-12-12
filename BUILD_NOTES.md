# Build notes

- Output spec read from the kit's RULES.txt / competition.yaml (text only; no
  kit code was run): program writes ONE image to `/output/entry.png`; gate is a
  whole PNG or JPEG, at most 1 MiB and 1024x1024 pixels.
- Fully procedural original drawing: supersampled (2x) vector-style shapes
  rasterised in pure Python, box-downsampled, encoded as 8-bit RGB PNG.
  No fonts, photos, or third-party assets; the single word "FREEZE!" uses a
  tiny hand-drawn 5x7 bitmap glyph set defined in main.py.
- Joke is visual first (guard milk + flashlight beam + escaping cake with a
  missing slice + frozen dance party), sized with large shapes so it reads at
  thumbnail size; text is one short bubble, not carrying the joke.
- Runtime check refuses to write if the PNG would exceed 1 MiB.
- Tested locally with `MAKEFUN_OUTPUT_DIR` pointed at a temp dir; dimensions,
  format and byte size verified, image visually inspected.
- Not submitted; awaiting owner confirmation.
