# Molang + timing cheat-sheet for Bedrock animations

Molang is Bedrock's expression language. In animations you mostly need
`query.anim_time` (seconds since this animation started) and a few queries
for movement-driven tracks. Angles: `math.sin/cos` take **degrees** in
Bedrock Molang (not radians) - `math.sin(query.anim_time * 180)` completes
a full cycle every 2 seconds (180°/s × 2 s = 360°).

## Patterns (drop into `--molang`, or as string keyframe values)

```molang
// Gentle bob on one axis (position y): ±0.75 units, 2 s period
math.sin(query.anim_time * 180) * 0.75

// Limb swing, opposite phases for left/right arms (walk/idle sway)
math.sin(query.anim_time * 180) * 12                                (leftArm rotation x)
math.sin(query.anim_time * 180 + 180) * 12                          (rightArm rotation x)

// Breathing: slow scale pulse 1.00 -> 1.04 (scale channel, all axes)
1 + math.sin(query.anim_time * 90) * 0.02 * 2  -> simpler: 1.0 + math.sin(query.anim_time * 90) * 0.04

// Head yaw drift
math.sin(query.anim_time * 45) * 12

// Walk cycle driven by ground speed (needs the entity to feed the query;
// variable available when the animation controller sets it):
math.sin(query.anim_time * 360 * 0.5) * 30 * query.ground_speed   // illustrative - check your queries
```

Multi-axis Molang: a channel value can be an array with a *string per
component* in hand-authored JSON:

```json
"rotation": { "0.0": [ "math.sin(query.anim_time * 180) * 8", 0, 0 ] }
```

The bundled CLI writes a single Molang string for the whole channel; use
it for single-axis tracks (the common case) and hand-edit JSON only when
you truly need mixed axes.

## Timing recipes

- **Loop-safe sines:** pick `anim_time` multiplier so the period divides
  `animation_length`: 180°/s → 2 s loop; 360°/s → 1 s; 90°/s → 4 s.
- **Bob beats:** position keyframes at 0 / mid / end with the mid value
  raised - the tutorial's ghost: `0 → [0,1.5,0] @1s → 0 @2s`, linear or
  catmullrom.
- **Walk cycle skeleton** (length 1 s, `lerp_mode: catmullrom`):
  leftLeg.rotation.x `25 @0, -25 @0.5, 25 @1`; rightLeg opposite phase;
  leftArm opposite to its same-side leg; body.position.y small dip at
  `0.25`/`0.75`.
- **Snappy vs floaty:** `easing: easeinoutquad` on keyframe objects for
  attacks/deaths; plain sine Molang for everything ambient.

## Gotchas

- `query.anim_time` resets per animation start - sine tracks are
  continuous within one play-through, fine for loops.
- Numeric keyframes interpolate *between keys*; a Molang string at one
  key makes the whole channel effectively Molang-driven - don't mix.
- Degrees, not radians, for `math.sin/cos` - the #1 cause of "it vibrates
  insanely fast".
- Test long-running idles in game for drift: floating-point `anim_time`
  grows unbounded; sine keeps it bounded, linear accumulation does not.
