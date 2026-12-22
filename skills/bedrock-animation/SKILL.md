---
name: bedrock-animation
description: "Author and validate Minecraft Bedrock entity animations (.animation.json) headlessly: bobbing/idle loops, walk cycles, limb swings, head tracking and Molang-driven motion. Use whenever a Bedrock model (built in Blockbench or with bedrock-headless-modeling) needs animation - creating an animation file, adding rotation/position/scale keyframes to bones, making a procedural Molang expression, fixing 'animation_length' or bone-name mismatches, or validating animations against a geometry file. Uses the sibling skill's bedrock_cli.py when available."
license: MIT
compatibility: "Needs the bedrock_cli.py from the sibling bedrock-headless-modeling skill (install both skills together), Python 3.9+. The references in this skill are useful standalone even without the CLI."
metadata:
  version: "1.0"
  domain: "minecraft-bedrock"
---

# Bedrock Animation (headless)

Animations move **bones named in the geometry**. If the geometry and the
animation disagree on a bone name, the part simply stays still in-game -
no error. So the workflow is always: know the bone names → add keyframes →
validate *against the geometry*.

## Locate the CLI

This skill shares `bedrock_cli.py` with the sibling skill
`bedrock-headless-modeling`. Find it (first hit wins):

```bash
CLI=$(find ~/.claude/skills .claude/skills .agents/skills -name bedrock_cli.py 2>/dev/null | head -1)
# or, inside this repo: skills/bedrock-headless-modeling/scripts/bedrock_cli.py
python3 "$CLI" --help
```

If no CLI is available, author the JSON by hand following
`references/animation-format.md` and check it against the rules there.

## Workflow

```bash
CLI=path/to/bedrock_cli.py

# 0. Bone names are the API contract - list them first
python3 $CLI list-bones ghost.geo.json

# 1. Create the animation file (loop + length up front)
python3 $CLI new-anim ghost.animation.json --id animation.ghost.idle --loop --length 2

# 2. Keyframes: numeric values...
python3 $CLI anim-add-keyframe ghost.animation.json --bone body --channel position --time 0 --value 0,0,0
python3 $CLI anim-add-keyframe ghost.animation.json --bone body --channel position --time 1 --value 0,1.5,0
python3 $CLI anim-add-keyframe ghost.animation.json --bone body --channel position --time 2 --value 0,0,0   # loop point = start pose

#    ...or a Molang expression evaluated every frame (best for swings/bobs)
python3 $CLI anim-add-keyframe ghost.animation.json --bone leftArm --channel rotation --time 0 \
    --molang "math.sin(query.anim_time * 180) * 8"

# 3. Validate against the geometry - catches mistyped bones, over-long keys
python3 $CLI anim-validate ghost.animation.json --geo ghost.geo.json
python3 $CLI anim-list ghost.animation.json
```

## Rules that bite

1. **Channels are `rotation`, `position`, `scale`** - nothing else.
   Rotation values are degrees `[x, y, z]`; position/scale are offsets
   (scale `[1,1,1]` = unchanged).
2. **A looping animation must end where it starts** (same pose at
   `time=0` and `time=animation_length`), or it visibly snaps each cycle.
   Molang-sine tracks loop naturally if the period divides the length.
3. **`animation_length` must cover the last keyframe.** The CLI extends it
   automatically when you add a later keyframe - but if you hand-edit,
   check. Validate will flag it.
4. **Numbers vs Molang strings:** a keyframe value is either `[x,y,z]`
   numbers (interpolated between keyframes) or a Molang string (evaluated
   continuously). Mixing a Molang track with numeric keyframes on the same
   channel overrides/interpolates unexpectedly - one style per channel.
5. **Interpolation:** default is linear between keyframes;
   `"lerp_mode": "catmullrom"` on the animation smooths motion (nicer
   walk cycles). Keyframe objects `{"post": [...], "easing": "easeinoutquad"}`
   give per-keyframe easing - see `references/animation-format.md`.
6. **Don't animate bones that don't exist**, and don't forget: renaming a
   bone in the geometry (`rename-bone`) silently breaks these tracks.
   Re-run `anim-validate --geo` after any geometry rename.

## Recipes

Idle bob + sway, walk-swing arms, and Molang one-liners are collected in
`references/molang-cheatsheet.md` - start there before inventing timings.

## Wiring it into the entity

An animation file does nothing until the client entity references it
(`animations` map + `scripts.animate` - `scaffold-pack` from the sibling
skill generates a working stub) and, for anything beyond always-on loops,
an animation controller decides state transitions. Use the always-on
`scripts.animate` list only for idle loops; put behaviour-driven motion in
a controller.

## Handoff checklist

- [ ] `anim-validate --geo <model>.geo.json` passes (exit 0)
- [ ] Loop point pose == start pose for every looping track
- [ ] `animation_length` ≥ last keyframe time on every track
- [ ] Entity/animation-controller references use the exact animation id
- [ ] User told: file location, animation id, and that state-driven
      switching needs a controller (not just this file)
