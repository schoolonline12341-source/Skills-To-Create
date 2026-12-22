# Minimal Bedrock pack structure (what scaffold-pack creates)

```
MyPack/
├── BP/                                   behaviour pack
│   └── manifest.json                     format_version 2, module type "data"
└── RP/                                   resource pack
    ├── manifest.json                     format_version 2, module type "resources", depends on BP
    ├── entity/<name>.entity.json         client entity: geometry/texture/animations
    ├── models/entity/<name>.geo.json     your geometry (copied by --geo-file)
    ├── animations/<name>.animation.json  your animations (copied by --anim-file)
    └── textures/entity/<name>.png        <- YOU supply this (never generated)
```

The generated client entity (`RP/entity/<name>.entity.json`) is a stub:

```json
{
  "format_version": "1.10.0",
  "minecraft:entity": {
    "description": {
      "identifier": "wiki:ghost",
      "materials": { "default": "entity_alphatest" },
      "textures": { "default": "textures/entity/ghost" },
      "geometry": { "default": "geometry.ghost" },
      "animations": { "idle": "animation.ghost.idle" },
      "scripts": { "animate": ["idle"] },
      "render_controllers": ["controller.render.default"]
    }
  }
}
```

## What the scaffold does NOT do (tell the user)

1. **No texture PNG.** Paint one at the geometry's `texture_width×height`
   following the UV layout (`auto-uv` output / `uv-mapping.md`), or paint
   over the UVs in Blockbench / any image editor.
2. **No behaviour-side entity definition** (`BP/entities/...`) with spawner,
   physics, loot etc. - and therefore nothing to summon yet unless the
   user already has one. The stub only wires the *client* appearance.
3. **Animation controllers/render controllers** beyond the vanilla defaults
   aren't created; add them when the entity needs state-driven animation.

## Testing in game

- Put RP+BP in the development-pack folders (Bedrock: Settings → Creator →
  or `%localappdata%\Packages\Microsoft.MinecraftUWP_...\LocalState\games\com.mojang\development_resource_packs`),
  enable both in the world, then summon via your BP entity definition.
- No texture yet? The model renders with the missing-texture checker -
  that's the fastest smoke test that geometry + entity wiring works.
- Geometry not showing at all: check identifier spelling across
  `.geo.json` ↔ entity `geometry.default`, and that `visible_bounds_*`
  aren't tiny.
