# Writing your own headless-modeling skills

The two skills in `skills/` are worked examples. This page distils the
rules they follow (the open Agent Skills format used by Claude Code,
Codex, Cursor and friends) so you can author the next one - a texture
painter, an entity wirer, a Blockbench-MCP driver - the same way.

## Anatomy

```
my-skill/
├── SKILL.md            # REQUIRED: frontmatter + instructions
├── scripts/            # optional: deterministic code the agent RUNS
├── references/         # optional: docs the agent reads ON DEMAND
└── assets/             # optional: templates, sample files to copy
```

**Progressive disclosure** is the whole design:

1. **Metadata** (frontmatter `name`+`description`, ~100 tokens) is loaded
   at startup for *every* installed skill. This is what the agent matches
   your request against.
2. **SKILL.md body** (< 500 lines, < ~5k tokens) loads only when the skill
   triggers. Keep it procedural: workflow, rules, commands.
3. **references/** load only when SKILL.md points at them for the task at
   hand. Depth costs nothing until needed - keep files focused, one level
   deep from SKILL.md (no reference chains).

## Frontmatter contract

```yaml
---
name: bedrock-texture-painter
description: "Paint or fix Bedrock entity textures headlessly ... Use when ..."
license: MIT
compatibility: "Python 3.9+ stdlib only; needs Pillow only for PNG writing."
metadata:
  version: "1.0"
---
```

| Field | Rule |
|---|---|
| `name` | Required. ≤64 chars, lowercase letters/digits/hyphens, no leading/trailing/double hyphen. **Must equal the folder name.** |
| `description` | Required, non-empty, ≤1024 chars, no XML tags. Must say **what it does AND when to use it**, in the user's words - it's a trigger, not a summary. Quote it if it contains `: `. |
| `license` | Optional, short name or bundled file reference. |
| `compatibility` | Optional, ≤500 chars: environment the skill needs (interpreters, network…). |
| `metadata` | Optional free-form string map (version, domain…). |
| `allowed-tools` | Optional/experimental pre-approved tools. Avoid unless you know your client's semantics. |

Stick to the spec's fields only - some validators (e.g. `skills-ref`)
hard-reject unknown keys, and others silently ignore misspellings.

## Writing the body: patterns that work in these two skills

1. **Lead with the decision**, not a lecture. ("Choose your route first"
   table beats three paragraphs of background.)
2. **Core rules first**, numbered, each one a scar from a real failure:
   names are contracts; validate after every batch; never hand-edit the
   big file. An agent whose context gets compacted keeps the top - front
   load the invariants.
3. **Scripts do determinism, prose does judgement.** Parsing JSON, packing
   UVs, checking bounds → code in `scripts/`. *Which* bones a ghost needs
   → SKILL.md. If you find the model computing coordinates in its head,
   move that computation into a script.
4. **Every workflow ends in a check.** `validate`, `anim-validate --geo`,
   a test command. Skills without a verification step produce confident
   garbage.
5. **Reference files answer one question each** (`uv-mapping.md`,
   `molang-cheatsheet.md`) and SKILL.md says *when* to read them:
   "Details: `references/geometry-format.md`" inline, at the point of need.
6. **Handoff checklist** at the end: the things the user still owes
   (texture PNG, gameplay behaviour) stated plainly. Skills that hide
   their limits create support tickets.
7. **Copy-paste commands with real flags.** Test every command in the
   skill before shipping it - if `--origin -2,0,-2` breaks your argparse,
   your users' agents will hit it on line one (ask us how we know).

## Description = trigger: before/after

```yaml
# ❌ nobody asks for this, nothing matches
description: "A skill about Bedrock models and animations."

# ✅ user's words, both halves of the contract
description: "Model, edit, UV-map, validate and convert Minecraft Bedrock
geometry (.geo.json) and Blockbench (.bbmodel) models HEADLESSLY. Use when
asked to create or modify a Bedrock entity model, add bones/cubes, fix UVs,
or convert .bbmodel to .geo.json - especially where Blockbench can't open."
```

Also name the *near-miss* cases it shouldn't grab when confusion is likely
("…for Java Edition block models use X instead").

## Skeleton to copy

```md
---
name: my-skill
description: "Does X headlessly. Use when the user asks to Y or Z."
license: MIT
metadata:
  version: "1.0"
---

# My Skill

One-sentence purpose + what tool does the deterministic work.

## Core rules
1. ...
2. ...

## Workflow
\`\`\`bash
python3 scripts/tool.py step-one ...
python3 scripts/tool.py validate ...   # always end with the check
\`\`\`

## Details on demand
- Format deep-dive: `references/format.md`
- Recipes: `references/recipes.md`

## Handoff checklist
- [ ] validation passes
- [ ] user told what remains manual
```

## Pre-flight checklist

- [ ] Folder name == `name:`; frontmatter parses (quote descriptions with `: `)
- [ ] Every command in SKILL.md actually ran, in order, on a fresh copy
- [ ] Scripts are self-contained or state their deps; errors go to stderr
      with actionable messages and non-zero exits
- [ ] SKILL.md < 500 lines; detail pushed to `references/`
- [ ] Installed the way your target agent expects and triggered it with a
      natural-language request (Claude Code: `~/.claude/skills/` or
      `.claude/skills/`; Codex-style: `.agents/skills/`; invoke by name or
      let the description match)
- [ ] No secrets, absolute home paths, or machine-specific state in scripts
- [ ] `tests/` cover the script's failure modes, not just happy paths

## Keep skills composable

Small skills that do one job and reference a shared CLI (as
`bedrock-animation` borrows `bedrock_cli.py`) beat one mega-skill: less
context per trigger, easier to test, and the agent picks the right tool
for the sub-task. If two skills keep needing each other's scripts, extract
the script into the more fundamental one and have the other *locate* it
documented-ly - never copy-paste diverging versions.
