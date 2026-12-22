# Bedrock geometry format (.geo.json) - the parts that matter

Top level:

```json
{
  "format_version": "1.21.0",
  "minecraft:geometry": [
    {
      "description": {
        "identifier": "geometry.ghost",
        "texture_width": 64,
        "texture_height": 64,
        "visible_bounds_width": 3,
        "visible_bounds_height": 3.5,
        "visible_bounds_offset": [0, 1.25, 0]
      },
      "bones": [ ... ]
    }
  ]
}
```

- `format_version` - use `"1.21.0"` for new files. Older files in the wild
  use `"1.16.0"` / `"1.12.0"`; those mostly still load, but don't author new
  models in them. 1.21.0 adds per-face `uv_rotation` (0/90/180/270) and
  `normalized_uvs` support.
- `minecraft:geometry` is a list-copy per identifier; one file can hold
  several geometries. The bundled CLI edits the first entry.
- `description.texture_width/height` - pixel size of the texture this model
  will be paired with. Box/per-face UVs are authored in texel units against
  this size (unless a face sets `normalized_uvs: true`).
- `visible_bounds_*` - how far the renderer looks for the model before
  culling it. Too small = model pops out of existence at screen edges.
  Roughly: width/height in *blocks* (16 units), offset from origin. If your
  model is 40 units tall, height needs to be ≥ 2.5, offset ≈ half height.

## Bones

```json
{ "name": "head", "parent": "body", "pivot": [0, 16, 0],
  "rotation": [0, 0, 0], "mirror": false, "cubes": [ ... ] }
```

- `name` - unique within the geometry. Animation tracks and
  `bone_visibility` refer to bones by this exact string (case-sensitive).
- `parent` - another bone's name; omit for roots. Cycles and dangling
  parents are invalid (the CLI validator catches both).
- `pivot` - the point (model space) the bone rotates around. Put it at the
  joint: neck for a head, shoulder for an arm, hip for a leg.
- `rotation` - resting rotation in degrees `[x, y, z]`, applied on top of
  animation. Prefer animating from 0 and leaving this unset unless the
  part's rest pose is genuinely rotated.
- `mirror` - mirrors the UVs of the bone's (unrotated) cubes about the x
  axis, flipping east/west faces. Use for left/right pairs instead of
  authoring mirrored UV layouts.

## Cubes

```json
{ "origin": [-5, 16, -5], "size": [10, 10, 10], "uv": [0, 0],
  "pivot": [0, 16, 0], "rotation": [0, 0, 0], "inflate": 0.25, "mirror": false }
```

- `origin` - unrotated lower corner (minimum x/y/z), model units.
- `size` - extents from origin; every component > 0.
- `pivot` + `rotation` - rotating a cube rotates it around its own `pivot`
  (defaults to the bone pivot - usually wrong for a floating part, so set
  it explicitly: the CLI's `add-cube --rotation` path wants `--cube-pivot`).
- `inflate` - grows the box by this many units on *every* side without
  changing UV layout. Classic use: slightly puffy clothing/armor over a limb.
- `mirror` - per-cube version of the bone flag.

Coordinate reminders: 16 units = 1 block; +Y is up; by convention feet at
y=0 and the model centred on x=0/z=0 so animations and ground placement
behave. Fractional values (e.g. `4.625`) are legal and common for pivots.
