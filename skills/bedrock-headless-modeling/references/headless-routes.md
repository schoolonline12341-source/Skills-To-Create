# Headless Blockbench routes beyond the bundled CLI

Three ways to do Blockbench-type work with an AI agent and no clicking.
This skill's `bedrock_cli.py` is **Route A**; routes B and C use the
third-party **Blockbench MCP plugin** (community project, not affiliated
with Blockbench or Mojang - verify the repo/releases yourself before use).

## Route A - bundled pure-Python CLI (default)

- Needs: Python 3.9+, nothing else. Works on any OS, in CI, in agent
  sandboxes without a display.
- Scope: Bedrock cubes/bones/UVs, validation, `.bbmodel` ⇄ `.geo.json`
  (cubes+groups), animations, pack scaffolding. No rendering, no meshes,
  no PBR.
- Best for: scriptable Bedrock model production; this repo's tutorial.

## Route B - headless MCP server over stdio (no editor at all)

The plugin ships a standalone server that edits `.bbmodel` files directly:

```bash
# run straight from GitHub (requires Node with npx):
npx -y github:jasonjgardner/blockbench-mcp-plugin --root /absolute/path/to/models

# register with Claude Code:
claude mcp add bbmodel --transport stdio -- npx -y github:jasonjgardner/blockbench-mcp-plugin --root /absolute/path/to/models
```

- `--root` is **required** and sandboxes all file access to that directory.
- Each agent starts its own process → parallel agents, revision checks and
  lock files prevent overwrites. Headless edits do **not** appear in an
  already-open Blockbench window (reopen the file there).
- Tools include `bbmodel_create`, `bbmodel_edit`, `bbmodel_validate`,
  `bbmodel_render`, `bbmodel_export_bedrock_geometry`, plus cubes/meshes/
  textures/PBR/UV/animation/camera tools. Rendering needs Node 23.6+ and a
  GPU; the non-render tools work without them.
- Exports Bedrock `.geo.json`, Java block/item models and modded entity
  classes. On Windows, launching `npx` from some clients needs
  `"command": "cmd"` with `"/c"` prepended to args.

## Route C - Blockbench desktop + plugin over HTTP (human watches)

1. In Blockbench: **File → Plugins → Load Plugin from URL**:
   `https://jasonjgardner/blockbench-mcp-plugin/.../mcp.js`
   (use the exact URL from the plugin's current release page).
2. Keep Blockbench **open**; the plugin serves MCP over HTTP on loopback,
   default `http://localhost:3000/bb-mcp`
   (Settings → General → MCP Server Port / Endpoint).
3. Register it, e.g. Claude Code:
   `claude mcp add blockbench --transport http http://localhost:3000/bb-mcp`

**Token-saving variant:** instead of registering the MCP server (its tool
schemas are large), some users drive the same endpoint through a tiny shell
CLI (`bb list`, `bb schema <tool>`, `bb <tool> '<json>'`) so the agent only
loads schemas it actually calls. The plugin endpoint is the same:
`BB_MCP_URL` env var overrides the default URL.

## Security (applies to B and C)

- The desktop server defaults to **loopback only** (127.0.0.1/::1) and
  rejects non-loopback Origin/Host headers (DNS-rebinding protection). If
  you bind it to `0.0.0.0`/`::` for WSL2/VM access, anyone who can reach the
  port can call every tool - there is **no authentication**. Firewall it.
- Keep **`risky_eval` off** unless you truly need arbitrary JS evaluation
  inside Blockbench.
- Route B's `--root` sandbox is the model to copy: always scope an agent's
  file access to the models directory it is meant to touch.

## Which route when

| Need | Route |
|---|---|
| Bedrock `.geo.json` cubes/bones, fast, portable, testable | A |
| Edit a big `.bbmodel`, meshes/PBR, render previews, multiple agents | B |
| Human art-directing in the GUI while the agent helps | C |
| CI/sandbox with no Node, no display, no network installs | A |
