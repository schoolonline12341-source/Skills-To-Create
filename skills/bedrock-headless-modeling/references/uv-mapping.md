# UV mapping for Bedrock cube models

Two systems, one texture. Choose per cube.

## Box UV (default, `[u, v]`)

One origin point; Bedrock lays out all six faces from the cube size:

```
texture row 1 (height = dz):         [ top/up  ][ bottom/down ]
row 2 (height = dy):  [ west ][ north ][ east ][ south ]
total footprint:  width = 2*dx + 2*dz,  height = dy + dz
```

Example: an 8×8×8 head at `[0, 0]` occupies x 0..24, y 0..16 of the texture.
Texture size must accommodate the footprint or faces sample outside the
image (the CLI validator errors on this).

Box UV pros: compact, no per-face bookkeeping, mirrors cleanly.
Cons: every face of a cube is a contiguous chunk of the same pattern - fine
for skin-like textures, limiting for bespoke faces (eyes on one side).

## Per-face UV (object)

```json
"uv": {
  "north": { "uv": [8, 8],  "uv_size": [8, 8] },
  "south": { "uv": [24, 8], "uv_size": [16, 8] },
  "up":    { "uv": [8, 0],  "uv_size": [8, 8], "uv_rotation": 90 }
}
```

- Faces: `north` (-z) `south` (+z) `east` (+x) `west` (-x) `up` (+y)
  `down` (-y). **An omitted face is not rendered.**
- `uv` is the texel at the face's upper-left (orientation per face; the
  `down` face's origin is its back-down-right corner when facing north -
  in practice: if the bottom looks rotated in-game, tweak `uv_rotation`
  or flip `uv_size` signs).
- `uv_size` defaults to the face's real size if omitted; **negative values
  flip** the mapping (a legitimate trick, the validator tolerates it).
- `uv_rotation` (1.21.0+): 0/90/180/270 clockwise before applying.
- `normalized_uvs: true` switches that face to 0..1 coordinates instead of
  texels.

Authoring workflow with the CLI:

```bash
python3 $CLI set-uv model.geo.json --bone head --prefix... # (no) - use:
python3 $CLI set-uv model.geo.json --bone head --uv 0,0          # box
python3 $CLI set-uv model.geo.json --bone head --per-face faces.json
python3 $CLI auto-uv model.geo.json --tex-w 64 --tex-h 64        # pack the rest
```

`faces.json` for `--per-face` is just the face object above.

## Texture-space hygiene

- Keep every rect inside `[0, texture_width] × [0, texture_height]` - the
  validator checks box footprints and per-face rects.
- Bleeding: adjacent faces sharing edge texels is the classic Bedrock look;
  mip bleeding at distance is normal for these models. Don't inset by 1px
  "to be safe" - it makes seams *more* visible on entity textures.
- Mirrored bones (`mirror: true`) flip east/west faces' UVs - author the
  texture once for one side.
- `auto-uv` packs tallest-first on shelves. It is a layout *starting
  point*, not art direction: if the user's texture already exists with an
  intended layout, read the existing UVs (`info` won't show them - open the
  JSON) and place new cubes into free rectangles instead of re-packing.
