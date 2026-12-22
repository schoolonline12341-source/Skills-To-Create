# Bedrock animation format (.animation.json) essentials

```json
{
  "format_version": "1.10.0",
  "animations": {
    "animation.ghost.idle": {
      "loop": true,
      "animation_length": 2,
      "lerp_mode": "catmullrom",
      "bones": {
        "body": {
          "position": { "0.0": [0, 0, 0], "1.0": [0, 1.5, 0], "2.0": [0, 0, 0] },
          "rotation": { "0.0": "math.sin(query.anim_time * 90) * 4" }
        }
      }
    }
  }
}
```

- `format_version` - `"1.10.0"` is the safe current value for entity
  animations.
- Animation id convention: `animation.<entity>.<action>` (e.g.
  `animation.ghost.idle`, `animation.ghost.walk`). The entity JSON and
  controllers must reference this string exactly.
- `loop` - `true`, `false` (default), or `"hold_on_last_frame"`
  (plays once, holds the final pose - for death/death-like states).
- `animation_length` - seconds. Omit it and the engine uses the last
  keyframe time; explicit is better for loops.
- `lerp_mode` - `"linear"` (default) or `"catmullrom"` (smooth spline;
  standard for walk cycles).
- `bones.<boneName>.<channel>` - channels: `rotation` (degrees),
  `position` (model-unit offsets), `scale` (multipliers, `[1,1,1]` =
  identity). Bone names must exist in the paired geometry.

## Keyframe values - three legal shapes

```json
"0.0": [0, 10, 0]                                            // numeric, interpolated
"0.5": "math.sin(query.anim_time * 180) * 12"                // Molang, continuous
"1.0": { "post": [0, 0, 0], "lerp_mode": "catmullrom",
         "easing": "easeinoutquad" }                        // keyframe object
```

- Times are seconds as string keys; `"0"`, `"0.0"`, `"1.5"` all fine,
  keep them sorted for readability (the CLI does this for you).
- Keyframe objects also support a `"pre"` value for catmullrom tangents -
  rarely needed by hand; the CLI writes plain values/strings.
- `easing` names include `linear`, `easeinquad`, `easeoutquad`,
  `easeinoutquad`, `easeincubic`... (full list in the Bedrock animation
  docs). Only valid on keyframe objects.

## Common silent failures

| Symptom in game | Likely cause |
|---|---|
| One part never moves | Bone name typo / renamed in geometry only; Molang track accidentally overridden by numeric keys on same channel |
| Pose snaps every loop | Loop end pose ≠ start pose |
| Animation stops early | Keyframe time > `animation_length` (clipped) |
| Part moves but looks mechanical | Linear interpolation on a cycle - switch `lerp_mode` or add midpoints |
| Nothing plays at all | Entity `scripts.animate`/controller doesn't reference this id, or file not loaded in the RP (`animations/` folder) |
