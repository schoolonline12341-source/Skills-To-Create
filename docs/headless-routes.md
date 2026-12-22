# Headless routes in depth: CLI vs Blockbench MCP (stdio & HTTP)

This repo's default is **Route A**, a dependency-free Python CLI. But
"headless Blockbench-type programs" exist on a spectrum, and the golden
rule is: *use the lightest route that can do the job.* This page documents
the other two routes - both powered by the community **Blockbench MCP
plugin** (not affiliated with Blockbench/Mojang; always fetch it from its
current official repo/release page and read its docs there - commands
below are the widely published setup as of writing and may drift).

## Route A - bundled CLI (this repo)

```bash
python3 skills/bedrock-headless-modeling/scripts/bedrock_cli.py --help
```

- Python 3.9+ stdlib only. No display, no Node, no network installs.
- Deterministic, diff-friendly, unit-tested (`tests/`).
- Scope: Bedrock cube geometry (bones/cubes/UV/mirror/validate),
  `.bbmodel`⇄`.geo.json` for cubes+groups, animation keyframes, pack
  scaffolding. No rendering, no free meshes, no PBR textures.

## Route B - headless MCP server over stdio (no Blockbench runs at all)

The plugin ships a standalone server that edits **.bbmodel files directly**
over stdio, so the editor never opens:

```bash
# ad-hoc run (Node + npx required; --root is REQUIRED and sandboxes file access):
npx -y github:jasonjgardner/blockbench-mcp-plugin --root /absolute/path/to/models

# Claude Code:
claude mcp add bbmodel --transport stdio -- npx -y github:jasonjgardner/blockbench-mcp-plugin --root /absolute/path/to/models
```

Generic MCP client config (Cursor / VS Code / Claude Desktop style):

```json
{
  "mcpServers": {
    "bbmodel": {
      "command": "npx",
      "args": ["-y", "github:jasonjgardner/blockbench-mcp-plugin", "--root", "/absolute/path/to/models"]
    }
  }
}
```

On Windows some clients can't launch `npx` directly: use `"command": "cmd"`
and prepend `"/c"` to `args`.

Behaviour worth knowing:

- **Parallel agents** each get their own process; revision checks + lock
  files stop agents overwriting each other's edits.
- Headless edits **do not** live-update an already-open Blockbench window -
  reopen the model there if you want to look at it.
- Tool families (`bbmodel_*`): create/edit/validate `.bbmodel`, render,
  export Bedrock `.geo.json`, Java block/item models, modded entity
  classes; cubes, meshes, textures, PBR, UVs, animations, cameras.
- **Rendering needs Node 23.6+ and a GPU**; non-render tools work without.
- No API key needed; the server is local (stdio).

## Route C - Blockbench desktop + MCP plugin over HTTP

For "agent drives the editor I'm watching":

1. Blockbench → **File → Plugins → Load Plugin from URL**, paste the
   plugin's `mcp.js` URL from its release page
   (`https://jasonjgardner.github.io/blockbench-mcp-plugin/mcp.js` at time
   of writing).
2. Keep Blockbench **open with your model loaded**.
3. Settings → General: confirm **MCP Server Port** (default `3000`) and
   **MCP Server Endpoint** (default `/bb-mcp`); endpoint is then
   `http://localhost:3000/bb-mcp`.
4. Register with your client, e.g. Claude Code:
   `claude mcp add blockbench --transport http http://localhost:3000/bb-mcp`
   or, for JSON-config clients, the `blockbench` entry with
   `npx -y mcp-remote http://localhost:3000/bb-mcp` (see Route B snippet).

### Token-saving CLI variant

Registering the full MCP server dumps every tool schema (~100+ tools) into
the agent's context. A popular pattern instead is a tiny shell CLI in
front of the same endpoint:

```bash
node bb.mjs list [filter]          # what's callable right now (short output)
node bb.mjs schema place_cube      # one tool's parameters, on demand
node bb.mjs place_cube '{"bone":"body", ...}'   # the call itself
node bb.mjs capture_screenshot '{"max_size":768,"format":"jpeg"}'
```

Endpoint overridable via `BB_MCP_URL`. This is essentially "Route A
thinking applied to Route C": pull schemas lazily, keep outputs small.
If you build such a wrapper, ship it as a **skill** (see
`skill-authoring.md`) so agents know the convention.

## Comparison

| | A: bundled CLI | B: headless MCP (stdio) | C: desktop MCP (HTTP) |
|---|---|---|---|
| Installs | Python 3.9+ | Node 18+/npx | Blockbench + plugin |
| GUI needed | No | No | Yes (open, model loaded) |
| Works in CI/sandboxes | ✅ | ⚠️ (Node; render needs GPU) | ❌ |
| Meshes / PBR / renders | ❌ | ✅ | ✅ |
| Bedrock `.geo.json` out | native | export tool | export tool |
| Parallel agents | ✅ (separate files/processes) | ✅ by design | ❌ single editor |
| Context cost for agent | skill only, commands are small | MCP schemas | large, unless CLI-wrapped |

## Security notes (B and C) - read before exposing anything

- The desktop server listens on **loopback only** by default and rejects
  requests with non-loopback Origin/Host headers (DNS-rebinding defence
  against malicious web pages driving your editor).
- Binding it to `0.0.0.0`/`::` (sometimes needed from WSL2/VMs) removes
  that protection: **there is no authentication**. Anyone who can reach
  the port can call every tool. Firewall it or don't do it.
- Keep **`risky_eval` disabled** in plugin settings unless you genuinely
  need arbitrary JavaScript evaluation inside Blockbench.
- Route B's mandatory `--root` is the right paradigm for any route:
  scope the agent to exactly the models directory it may touch.

## Decision guide

- Scripting Bedrock cube models, batches, CI, agent sandboxes → **A**
- Big `.bbmodel`, meshes/PBR/materials, preview renders, no editor → **B**
- Human art-directing live in Blockbench with agent assistance → **C**
  (ideally through the thin-CLI wrapper above)
