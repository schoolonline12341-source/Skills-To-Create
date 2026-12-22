# Skills To Create — Headless Blockbench-style modeling for Bedrock (for AI agents)

Build Minecraft **Bedrock Edition** models the Blockbench way — bones, cubes,
UVs, animations, `.bbmodel` ⇄ `.geo.json` conversion, pack scaffolding —
**entirely headless**: no GUI clicking, from a terminal, script, CI job, or
AI coding agent. This repo is a tutorial + two ready-to-install Agent
Skills + the small deterministic CLI those skills teach the agent to drive.

> **Start here:** [`docs/TUTORIAL.md`](docs/TUTORIAL.md) — a 7-lesson
> walkthrough that builds, animates, validates and packages a ghost entity
> using nothing but Python.

## Quickstart (30 seconds, Python 3.9+ only)

```bash
CLI=skills/bedrock-headless-modeling/scripts/bedrock_cli.py

python3 $CLI new-geo ghost.geo.json --id geometry.ghost --template ghost
python3 $CLI add-bone ghost.geo.json --name skirt --parent body --pivot 0,6,0
python3 $CLI add-cube ghost.geo.json --bone skirt --origin -2,0,-2 --size 4,6,4
python3 $CLI auto-uv ghost.geo.json
python3 $CLI validate ghost.geo.json
```

Better: run the whole guided path in the
[Tutorial](docs/TUTORIAL.md), or copy the finished result in
[`examples/ghost/`](examples/ghost/) (geometry + animation + `.bbmodel`)
and [`examples/ghost-pack/`](examples/ghost-pack/) (RP+BP skeleton).

## The three headless routes

| Route | What | Needs | Docs |
|---|---|---|---|
| **A. Bundled CLI** | `bedrock_cli.py` in the modeling skill | Python 3.9+ only | [Tutorial](docs/TUTORIAL.md) |
| **B. Blockbench MCP headless** | Plugin's stdio server edits `.bbmodel` files with no editor open (`npx -y github:jasonjgardner/blockbench-mcp-plugin --root <dir>`) | Node/npx | [`docs/headless-routes.md`](docs/headless-routes.md) |
| **C. Blockbench desktop + MCP** | Plugin in the app over `http://localhost:3000/bb-mcp`, human watches | Blockbench open | [`docs/headless-routes.md`](docs/headless-routes.md) |

Route A is the default everywhere in this repo: deterministic, testable,
works in sandboxes with no display. Routes B/C (community
[Blockbench MCP plugin](https://github.com/jasonjgardner/blockbench-mcp-plugin))
add meshes/PBR/rendering when you truly need them — with loopback-only
security caveats documented in `docs/headless-routes.md`. **Read those
before binding anything beyond localhost.**

## The skills (install these)

| Skill | Trigger it with… | Contains |
|---|---|---|
| [`bedrock-headless-modeling`](skills/bedrock-headless-modeling/SKILL.md) | "create/edit a Bedrock model, fix UVs, convert .bbmodel…" | SKILL.md workflow + `scripts/bedrock_cli.py` + format references |
| [`bedrock-animation`](skills/bedrock-animation/SKILL.md) | "animate this Bedrock model / add an idle loop…" | SKILL.md + animation/Molang references (shares the CLI) |

```bash
# Claude Code (personal) — or .claude/skills/ per-project, .agents/skills/ for Codex-style agents:
cp -r skills/bedrock-headless-modeling skills/bedrock-animation ~/.claude/skills/
```

Skills are plain Markdown + scripts: any agent that can read a file and run
shell commands can follow them. How to write your own:
[`docs/skill-authoring.md`](docs/skill-authoring.md).

## CLI command map

```
new-geo --template blank|humanoid|ghost   info / list-bones      validate
add-bone / add-cube                       set-uv / auto-uv
transform-cube / mirror / rename-bone     delete-bone / delete-cube
bbmodel-to-geo / geo-to-bbmodel
new-anim / anim-add-keyframe / anim-list / anim-validate [--geo]
scaffold-pack   (RP+BP manifests, entity stub, copies your files in)
```

Run `python3 …/bedrock_cli.py <command> --help` for flags. Negative
coordinates (`--origin -2,0,-2`) just work.

## Repo map

```
README.md                  this file
docs/TUTORIAL.md           7 lessons: concepts → build → animate → package → agents → write your own skill
docs/headless-routes.md    Route A vs B vs C setup, comparison, security
docs/skill-authoring.md    SKILL.md format rules, skeleton, pre-flight checklist
skills/...                 the two installable skills (SKILL.md + scripts/ + references/)
examples/ghost/            finished ghost: .geo.json + .animation.json + .bbmodel
examples/ghost-pack/       scaffolded RP+BP for the same ghost
tests/test_bedrock_cli.py  19 tests (stdlib unittest, no dependencies)
```

## Verify everything

```bash
python3 -m unittest discover -s tests -v
python3 skills/bedrock-headless-modeling/scripts/bedrock_cli.py info examples/ghost/ghost.geo.json
python3 skills/bedrock-headless-modeling/scripts/bedrock_cli.py anim-validate \
    examples/ghost/ghost.animation.json --geo examples/ghost/ghost.geo.json
```

## Honest limits

- Route A CLI converts **cube elements + groups** in `.bbmodel` (meshes,
  locators, embedded textures, timelines: warned-and-skipped). Need those?
  Route B/C.
- The pack scaffold wires **client appearance** only. A texture PNG and a
  behaviour-pack entity definition remain yours to supply — the skills say
  so explicitly instead of pretending otherwise.
- Bedrock format facts (1.21.0 geometry, per-face `uv_rotation`, box-UV
  layout, Molang degrees) are documented in each skill's `references/`.

## License

MIT — see [LICENSE](LICENSE). Blockbench and Minecraft are trademarks of
their respective owners; this is an independent community tutorial.
