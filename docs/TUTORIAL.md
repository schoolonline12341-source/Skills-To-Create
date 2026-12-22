# Tutorial: Headless Blockbench-style modeling for Bedrock, with AI skills

Build complete Bedrock entity models - geometry, UVs, animations, pack
skeleton - **without opening Blockbench**, by giving an AI agent skills +
a small deterministic CLI to "press the buttons" with. By the end you will
have built, validated and packaged a ghost entity with nothing but a
terminal, and you will know how to write skills like these yourself.

**You need:** Python 3.9+ (any OS). That's it for the main path.
Optional later lessons use Node/npx and/or the Blockbench desktop app.

---

## 0. The mental model (2 minutes)

A Bedrock model is three files that reference each other by name:

```
.geo.json          bones (skeleton, pivots) ── cubes (boxes) ── UV rects
     ▲                        │
     │ bone names             │ animation id
.animation.json   tracks: bone.rotation / .position / .scale over time
     ▲
entity.json        ties geometry + texture + animations together for a
                   spawned entity in-game
```

- **16 units = 1 block.** Model coords are in these units, Y up, feet at
  y=0, centred on x/z=0.
- A **bone** is a joint (head, arm…). Cubes are the visible boxes hanging
  off bones. Animations rotate bones; cubes follow.
- **UVs** say which part of the texture PNG each cube face samples.
- Bone/animation-id **names are contracts** - rename a bone in one file
  and you must rename it in the other, or that part silently freezes.

Everything in this tutorial is editing those names/numbers reliably.

## 1. Three ways to go "headless Blockbench"

| Route | Engine | GUI? | Depth |
|---|---|---|---|
| **A. Bundled CLI** (this repo) | `bedrock_cli.py`, pure Python | Never | Cubes, bones, UV, validation, `.bbmodel`⇄`.geo.json`, animation keyframes, pack scaffold |
| **B. Blockbench MCP, headless stdio** | Blockbench MCP plugin server | Never (edits `.bbmodel` files directly) | Full Blockbench: meshes, PBR, cameras, rendering, exports |
| **C. Blockbench desktop + MCP over HTTP** | Plugin inside the app, `http://localhost:3000/bb-mcp` | Open, human can watch | Same plugin tools, one shared live editor |

Route A is the fastest to trust: no installs beyond Python, every edit is
a diff-able JSON change, and the CLI *validates* instead of hoping. Use
B/C when you need features A deliberately doesn't have (meshes, renders).
Full setup/security notes: [`headless-routes.md`](headless-routes.md).

**Why CLI + skill, not just prompting an LLM with JSON?** An LLM juggling
a 2,000-line geometry file will misplace a comma or a UV. The CLI turns
modeling into small, named operations (`add-cube`, `mirror`, `auto-uv`)
and refuses to write invalid results. The *skill* tells the agent which
operations exist, in what order, and what to check afterwards.

## 2. Install the skills

A **skill** is a folder with a `SKILL.md` (YAML frontmatter + instructions)
plus optional `scripts/`, `references/`, `assets/`. Agents *discover*
skills by their `name`/`description` and load the body only when a task
matches - see [`skill-authoring.md`](skill-authoring.md) for how that
works. This repo ships two:

```
skills/
├── bedrock-headless-modeling/   # geometry, UV, conversion, pack scaffold
│   ├── SKILL.md
│   ├── scripts/bedrock_cli.py   # the CLI used in every lesson below
│   └── references/              # format deep-dives, loaded on demand
└── bedrock-animation/           # keyframes, Molang motion recipes
    ├── SKILL.md
    └── references/
```

Install options (copy **both** folders - the animation skill borrows the
modeling skill's CLI):

```bash
# Claude Code, personal (all projects):
cp -r skills/bedrock-headless-modeling skills/bedrock-animation ~/.claude/skills/

# Claude Code / Cursor / VS Code, per-project:
cp -r skills/bedrock-headless-modeling skills/bedrock-animation .claude/skills/

# Codex-style agents (read .agents/skills):
cp -r skills/bedrock-headless-modeling skills/bedrock-animation .agents/skills/
```

No special agent handy? The skills are plain Markdown - point any coding
assistant at `skills/bedrock-headless-modeling/SKILL.md` and it can follow
the same workflow.

Verify the CLI works before anything else:

```bash
python3 skills/bedrock-headless-modeling/scripts/bedrock_cli.py --help
python3 -m unittest discover -s tests -v   # 19 tests: geometry, UV, conversion, animation, packs
```

## 3. Lesson 1 - create a model from a template

```bash
CLI=skills/bedrock-headless-modeling/scripts/bedrock_cli.py
mkdir -p examples/ghost
python3 $CLI new-geo examples/ghost/ghost.geo.json --id geometry.ghost --template ghost
python3 $CLI info examples/ghost/ghost.geo.json
python3 $CLI validate examples/ghost/ghost.geo.json     # -> OK
```

Templates: `blank` (one root bone), `humanoid` (body/head/arms/legs),
`ghost` (the one we use here). `info` shows bones, pivots, cube counts -
**always inspect before you edit**, the same rule the skill teaches agents.

Open the file and look at the head bone. Notice the vocabulary:

```json
{ "name": "head", "parent": "body", "pivot": [0, 16, 0],
  "cubes": [ { "origin": [-5, 16, -5], "size": [10, 10, 10], "uv": [0, 0] } ] }
```

`origin` = the cube's lowest corner; `size` extends from there. So this
cube spans x −5…5, y 16…26, z −5…5 - a 10-unit head sitting on a neck
pivot at y=16. Negative coordinates are normal in modeling, which is why
the CLI accepts `--origin -2,0,-2` without shell-escape gymnastics.

## 4. Lesson 2 - add a part, get UVs for free

```bash
python3 $CLI add-bone examples/ghost/ghost.geo.json --name skirt --parent body --pivot 0,6,0
python3 $CLI add-cube examples/ghost/ghost.geo.json --bone skirt --origin -2,0,-2 --size 4,6,4
python3 $CLI auto-uv examples/ghost/ghost.geo.json
python3 $CLI validate examples/ghost/ghost.geo.json
```

`auto-uv` output: `skirt[0] size=4,6,4 footprint=16x10 uv=0,0`. Box UV
footprint for a cube is `2*(dx+dz)` wide × `(dy+dz)` tall - Bedrock unfolds
all six faces from that rectangle:

```
row 1 (dz tall):        [ top ][ bottom ]
row 2 (dy tall): [west][north][east][south]
```

It shelf-packs cubes that lack UVs into the declared texture (64×64 here)
and *errors* rather than overflowing. For art-directed textures, set UVs
explicitly (`set-uv --uv` for box, `--per-face faces.json` for per-face);
see the skill's `references/uv-mapping.md`.

## 5. Lesson 3 - transforms, mirror, rename (the daily verbs)

```bash
# Nudge / grow a cube
python3 $CLI transform-cube examples/ghost/ghost.geo.json --bone head --index 0 --move 0,1,0
python3 $CLI transform-cube examples/ghost/ghost.geo.json --bone head --index 0 --grow 0.5

# Mirror a whole bone about x=0 (finishes the left/right pair problem)
python3 $CLI mirror examples/ghost/ghost.geo.json --bone leftArm     # then restyle as needed

# Rotated cubes need their own pivot, or they orbit the origin:
python3 $CLI add-cube examples/ghost/ghost.geo.json --bone skirt --origin 2,0,-1 --size 6,1,4 \
    --rotation 0,0,25 --cube-pivot 2,0,1

# Rename safely: children’s parent fields are fixed for you
python3 $CLI rename-bone examples/ghost/ghost.geo.json --old skirt --new tail
python3 $CLI validate examples/ghost/ghost.geo.json
```

(The committed example under `examples/ghost/` keeps the name `skirt` and
skips the experimental rotations above - it is the clean end-state of
Lessons 1-2, ready to open in Blockbench via `ghost.bbmodel`.)

## 6. Lesson 4 - animate it

```bash
python3 $CLI new-anim examples/ghost/ghost.animation.json --id animation.ghost.idle --loop --length 2

# Numeric keyframes: bob up and (crucially for loops) back down
python3 $CLI anim-add-keyframe examples/ghost/ghost.animation.json --bone body --channel position --time 0 --value 0,0,0
python3 $CLI anim-add-keyframe examples/ghost/ghost.animation.json --bone body --channel position --time 1 --value 0,1.5,0
python3 $CLI anim-add-keyframe examples/ghost/ghost.animation.json --bone body --channel position --time 2 --value 0,0,0

# Molang keyframes: continuous arm sway. NOTE Bedrock math.sin takes DEGREES:
# 180°/s * 2s = one full cycle per loop - no snapping.
python3 $CLI anim-add-keyframe examples/ghost/ghost.animation.json --bone leftArm  --channel rotation --time 0 --molang "math.sin(query.anim_time * 180) * 8"
python3 $CLI anim-add-keyframe examples/ghost/ghost.animation.json --bone rightArm --channel rotation --time 0 --molang "math.sin(query.anim_time * 180 + 180) * 8"

python3 $CLI anim-validate examples/ghost/ghost.animation.json --geo examples/ghost/ghost.geo.json
python3 $CLI anim-list examples/ghost/ghost.animation.json
```

Try breaking it on purpose:

```bash
python3 $CLI rename-bone examples/ghost/ghost.geo.json --old body --new torso
python3 $CLI anim-validate examples/ghost/ghost.animation.json --geo examples/ghost/ghost.geo.json
# -> ERROR ... bone 'body' is not in the geometry
python3 $CLI rename-bone examples/ghost/ghost.geo.json --old torso --new body   # undo
```

That error is the whole point of cross-validating: in-game, a renamed bone
fails *silently* (the part just never moves).

## 7. Lesson 5 - convert to Blockbench, scaffold the pack

```bash
# A .bbmodel you can open in the real Blockbench GUI for hand-finishing:
python3 $CLI geo-to-bbmodel examples/ghost/ghost.geo.json examples/ghost/ghost.bbmodel

# ...and back (cube elements + groups; see skill reference for limits):
python3 $CLI bbmodel-to-geo examples/ghost/ghost.bbmodel /tmp/roundtrip.geo.json

# Minimal RP+BP skeleton with your files copied in:
python3 $CLI scaffold-pack examples/ghost-pack --name ghost --namespace wiki \
    --geo-id geometry.ghost --anim-id animation.ghost.idle \
    --geo-file examples/ghost/ghost.geo.json \
    --anim-file examples/ghost/ghost.animation.json
```

The scaffold writes manifests + a client-entity stub and copies your
geometry/animation into the RP. Two things it deliberately does **not**
give you (no honest tool can): the **texture PNG** (paint it at 64×64
following the UV layout, or paint over the UVs in Blockbench) and a
**behaviour-pack entity definition** (spawning/physics/loot). Until then
the model shows the missing-texture checker in-game - which is itself a
perfect smoke test for the geometry wiring.

## 8. Lesson 6 - hand it to an AI agent

With the skills installed (Lesson 2), prompts like these now trigger the
right skill automatically:

> "Make a Bedrock ghost entity model: floating sheet body, head, two arms,
> 64×64 texture space, plus a bobbing idle animation. Validate everything."

> "Add a tail bone to `model.geo.json` with two cubes, auto-UV it, and
> rename the leg bones to `legL`/`legR` - check my animation still matches."

> "Convert `hero.bbmodel` to a Bedrock `.geo.json` and report anything that
> didn't convert."

What to expect from a well-behaved agent run: it inspects with
`info`/`list-bones` first, edits via the CLI in small steps, validates
geometry *and* animation-after-rename, and tells you what still needs a
human (texture art, gameplay behaviour). If it starts hand-writing giant
JSON blobs instead of using commands, the skill's "core rules" exist
precisely to stop that - point it back at the SKILL.md.

## 9. Lesson 7 - write your own skill

You now own the pattern. A good next skill in this domain:

1. **Texture painter** - given a geometry's UV map, generates/validates a
   PNG at the right size (scripts do the deterministic pixel placement,
   the model only picks colours).
2. **Entity wirer** - BP entity definition + spawn egg + loot, validated
   against the RP stub scaffold-pack produced.
3. **Blockbench MCP driver** - Route B/C wrapper: description triggers on
   "render", "mesh", "PBR", hands off to the MCP server, keeps Route A CLI
   for simple cube work.

[`skill-authoring.md`](skill-authoring.md) covers the format rules
(frontmatter, description-as-trigger, progressive disclosure), a
copy-paste skeleton, and the pre-flight checklist. The two skills in this
repo are working reference implementations - imitate their shape:
short SKILL.md, depth in `references/`, deterministic work in `scripts/`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `validate`: "UV … exceeds texture" | Cube footprint bigger than remaining texture, or `texture_width/height` ≠ your PNG size. Raise tex size or `set-uv` explicitly. |
| Model invisible / pops out at screen edges | `visible_bounds_*` too small for the model size (CLI computes sane ones on bbmodel import; bump manually for hand-built monsters). |
| Part doesn't move in game | `anim-validate --geo` - bone renamed in geometry only, or animation id not referenced by entity/controller. |
| Loop "snaps" | End pose ≠ start pose; make loop length a whole number of sine cycles. |
| Arms swing like they're on espresso | Bedrock `math.sin` takes **degrees** - you wanted radians values. 180°/s = 2 s cycle. |
| `.bbmodel` part missing after conversion | Meshes/locators aren't converted by the CLI (warning printed). Use Route B (headless MCP) or model it as cubes. |
| `auto-uv`: overflow error | Legitimate: raise `--tex-w/--tex-h` (and the geometry description + PNG), or give big cubes explicit UVs. |
| Agent hand-edits JSON and corrupts it | Re-point it at the skill; insist on CLI + validate loop. JSON tab-indent/diffs stay clean that way. |

## Glossary

- **Bone / pivot / parent** - joint, its rotation point, its parent joint.
- **Box UV / per-face UV** - one `[u,v]` per cube vs explicit rect per face.
- **`.bbmodel`** - Blockbench's native project file (JSON, cube/mesh elements, outliner groups).
- **`.geo.json`** - Bedrock's runtime geometry file.
- **Molang** - Bedrock's expression language (`query.anim_time`, `math.sin`…).
- **Skill** - a folder (`SKILL.md` + scripts/references) an agent loads on demand.
- **MCP** - Model Context Protocol; the plugin's tool protocol for Routes B/C.
