# .bbmodel ⇄ .geo.json conversion (bundled CLI)

```bash
python3 scripts/bedrock_cli.py bbmodel-to-geo model.bbmodel out.geo.json
python3 scripts/bedrock_cli.py geo-to-bbmodel model.geo.json model.bbmodel
```

## What converts

| .bbmodel | .geo.json |
|---|---|
| `resolution.width/height` | `description.texture_width/height` |
| `model_identifier` (or file `name`) | `description.identifier`, normalised to `geometry.<name>` |
| Groups (`outliner` tree) | Bones: name, `origin`→`pivot`, nesting→`parent`, `rotation` preserved, `mirror_uv`→`mirror` |
| Cube elements (`from`/`to`) | `origin`/`size`; element `origin`+`rotation`→cube `pivot`/`rotation`; `inflate` preserved |
| Element faces with `uv` rects + texture index | Per-face UV objects `{uv, uv_size}` (+`uv_rotation` when set); faces with no texture are omitted |
| (computed) | `visible_bounds_*` tightened from actual cube extents |

Reverse direction reconstructs the same structures, including generating
per-face rects from box UV layout, so the `.bbmodel` opens correctly in the
Blockbench GUI (File → Open Model) for hand-finishing.

## Known limits (by design - know them before promising more)

- **Cube elements and groups only.** Meshes, locators, empties-as-joints,
  and texture *images* are skipped/ignored (a warning is printed per skipped
  element). Need meshes/PBR/rendering? Use the headless Blockbench MCP route
  - see `headless-routes.md`.
- **Box UV becomes per-face UV** on bbmodel→geo. Pixel-identical result,
  but the Bedrock file is more verbose and the compact box layout is lost.
  Round-tripping geo→bbmodel→geo preserves appearance; identifiers,
  bone/cube structure and origins are preserved, cube *order* within a bone
  is preserved.
- Cube `rotation` in .bbmodel without an element `origin` falls back to
  `[0,0,0]` pivot - check rotated cubes after conversion.
- Animations/timelines in .bbmodel are **not** converted by this CLI.
  Author Bedrock animations with the `bedrock-animation` skill instead.

Deterministic UUIDs (`uuid5` from bone/cube identity) mean re-running a
conversion produces identical files - diffs stay clean in git.
