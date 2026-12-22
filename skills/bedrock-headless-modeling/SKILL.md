---
name: bedrock-headless-modeling
description: "Model, edit, UV-map, validate and convert Minecraft Bedrock geometry (.geo.json) and Blockbench (.bbmodel) models HEADLESSLY - no GUI. Use when asked to create or modify a Bedrock entity/block/item model, add or move bones and cubes, fix UVs, mirror a part, convert .bbmodel to .geo.json (or back), validate geometry, or scaffold a resource pack - especially from an AI agent, script, or CI where Blockbench cannot be opened. Prefer the bundled bedrock_cli.py over hand-editing large JSON by hand."
license: MIT
compatibility: "Python 3.9+ (standard library only) for the bundled CLI. Optional routes need Blockbench desktop + its MCP plugin, or Node 18+ / npx - see references/headless-routes.md."
metadata:
  version: "1.0"
  domain: "minecraft-bedrock"
---

# Bedrock Headless Modeling

Build Blockbench-style models for Minecraft **Bedrock Edition** without opening
Blockbench. The bundled CLI (`scripts/bedrock_cli.py`) is the deterministic
tool: it edits geometry JSON in place, one small verified step at a time, so
an agent never has to reason about a 2,000-line JSON file in its head.

## Choose your route first

| Route | Needs | Use when |
|---|---|---|
| **A. Bundled CLI (this skill)** | Python 3.9+ only | Default. Scripted/agent/CI work, batch edits, `.geo.json` + cube-based `.bbmodel` conversion. Works in sandboxes with no GUI and no Node. |
| **B. Headless Blockbench MCP (stdio)** | Node 18+/npx | You want full Blockbench features (meshes, PBR, rendering) on `.bbmodel` files with no editor open. See `references/headless-routes.md`. |
| **C. Blockbench desktop + MCP plugin (HTTP)** | Blockbench app open, plugin loaded | A human is watching the model in the GUI while the agent drives it. See `references/headless-routes.md`. |

Do not start Route B/C machinery if Route A suffices - it usually does for
Bedrock cube models.

## Core rules (read before editing)

1. **16 model units = 1 block.** Coordinates are in these units, Y up, and by
   convention the model's feet sit at y=0, centred on x/z=0.
2. **Bones are the skeleton; cubes hang off bones.** A bone has a `pivot`
   (its rotation point, in model space), an optional `parent`, and `cubes`.
   Moving a parent bone moves the whole subtree. Animations target bone
   *names* - renaming a bone breaks animations until they are renamed too.
3. **`origin` is the cube's lowest corner** (smallest x/y/z); `size` extends
   positive from there. Sizes must be > 0.
4. **Box UV (default)** - one `[u, v]` per cube; Bedrock derives all six faces
   from the size. Footprint is `2*(dx+dz)` wide × `(dy+dz)` tall. **Per-face
   UV** - an object per face (`north/south/east/west/up/down`), each
   `{uv:[u,v], uv_size:[w,h]}`; an omitted face is not drawn.
5. **Validate after every batch of edits.** The validator catches duplicate
   bones, missing parents, parent cycles, non-positive sizes and UVs that
   run off the texture - all silent in-game failures otherwise.
6. **Never hand-edit huge geometry JSON wholesale.** Use the CLI commands
   below; read a file with `info`/`list-bones` first, change one thing,
   validate, repeat.

Details: `references/geometry-format.md`, `references/uv-mapping.md`.

## Bundled CLI workflow

All commands take the file as the first argument and rewrite it in place
(tab-indented, like Minecraft's own files). Negative coordinates work
(`--origin -2,0,-2`) - no shell escaping tricks needed.

```bash
CLI=scripts/bedrock_cli.py   # relative to this skill folder

# 1. Start (or inspect what you already have)
python3 $CLI new-geo ghost.geo.json --id geometry.ghost --template ghost   # blank|humanoid|ghost
python3 $CLI info model.geo.json
python3 $CLI list-bones model.geo.json

# 2. Structure: bones are joints, cubes are the visible boxes
python3 $CLI add-bone model.geo.json --name skirt --parent body --pivot 0,6,0
python3 $CLI add-cube model.geo.json --bone skirt --origin -2,0,-2 --size 4,6,4
python3 $CLI add-cube model.geo.json --bone head --origin -5,16,-5 --size 10,10,10 --uv 0,0

# 3. Adjust
python3 $CLI transform-cube model.geo.json --bone head --index 0 --move 0,1,0
python3 $CLI transform-cube model.geo.json --bone head --index 0 --grow 0.5
python3 $CLI mirror model.geo.json --bone leftArm          # whole bone, or --index N for one cube
python3 $CLI rename-bone model.geo.json --old tail --new skirt   # fixes child parents automatically
python3 $CLI delete-cube model.geo.json --bone head --index 0
python3 $CLI delete-bone model.geo.json --name skirt       # --cascade deletes children too

# 4. UVs
python3 $CLI auto-uv model.geo.json                        # shelf-packs cubes that lack UVs
python3 $CLI set-uv model.geo.json --bone head --uv 0,0    # box UV
python3 $CLI set-uv model.geo.json --bone head --per-face faces.json

# 5. Rotated cubes need a pivot, or they orbit the model origin
python3 $CLI add-cube model.geo.json --bone wing --origin 2,10,-1 --size 6,1,4 \
    --rotation 0,0,25 --cube-pivot 2,10,1

# 6. Always finish a batch with validation
python3 $CLI validate model.geo.json
```

Notes:

- `--index` is the cube's position inside its bone's `cubes` list (0-based).
  Indexes shift when you delete a cube - re-check with `info` if unsure.
- `auto-uv` errors (exit 2) instead of overflowing the texture; raise
  `--tex-w/--tex-h` or set explicit UVs for the big parts.
- Texture size lives in the geometry `description`
  (`texture_width/height`) and must match the real PNG.

## Converting to/from Blockbench

```bash
python3 $CLI bbmodel-to-geo model.bbmodel out.geo.json   # validates the result
python3 $CLI geo-to-bbmodel model.geo.json model.bbmodel # open in Blockbench GUI later
```

Scope and limits are documented in `references/bbmodel-conversion.md`
(cube elements + group hierarchy; meshes are skipped with a warning, and
box UV becomes per-face UV on the way to `.geo.json` - visually identical).

## Packaging

```bash
python3 $CLI scaffold-pack ./MyPack --name ghost --namespace wiki \
    --geo-id geometry.ghost \
    --geo-file ghost.geo.json --anim-file ghost.animation.json
```

This writes a minimal RP+BP (manifests, entity stub, copies your files in).
Pack layout, entity JSON and what-you-still-owe (a texture PNG, a real
behaviour definition) are in `references/pack-structure.md`.

## Animating

Use the sibling skill `bedrock-animation` (same CLI:
`new-anim`, `anim-add-keyframe`, `anim-validate --geo ...`). Bone names in
animations must match this geometry exactly - always validate animations
against the geometry file.

## Handoff checklist

Before telling the user a model is done:

- [ ] `validate` passes with no ERRORs (warnings reviewed, not ignored)
- [ ] Identifier is `geometry.<name>`, lowercase
- [ ] Texture size in `description` matches the PNG the user will supply
- [ ] `visible_bounds_*` are sane (huge models need bigger bounds)
- [ ] If bones were renamed/mirrored, animations were checked against it
- [ ] User knows: where the file is, how to open it in Blockbench
      (`geo-to-bbmodel` output or the `.geo.json` → File > Open Model),
      and that it still needs a texture PNG
