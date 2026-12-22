#!/usr/bin/env python3
"""
bedrock_cli.py - Headless, Blockbench-style modeling for Minecraft Bedrock.

Pure Python 3.9+ standard library. No Blockbench, no GUI, no npm/pip installs.

This is the deterministic "hands" an AI agent (or a script) uses instead of
clicking in a GUI: create/edit bones and cubes, lay out UVs, mirror parts,
validate geometry + animations, convert .bbmodel <-> .geo.json, and scaffold
a resource/behaviour pack. Every command reads a JSON file, changes it, and
writes it back pretty-printed (tab indent, like Minecraft's own files).

Examples:
    python3 bedrock_cli.py new-geo ghost.geo.json --id geometry.ghost --template ghost
    python3 bedrock_cli.py add-cube ghost.geo.json --bone head --origin -5,16,-5 --size 10,10,10 --uv 0,0
    python3 bedrock_cli.py auto-uv ghost.geo.json
    python3 bedrock_cli.py validate ghost.geo.json
    python3 bedrock_cli.py bbmodel-to-geo model.bbmodel out.geo.json
    python3 bedrock_cli.py new-anim ghost.animation.json --id animation.ghost.idle
    python3 bedrock_cli.py anim-add-keyframe ghost.animation.json --bone body --channel rotation --time 0 --value 0,0,0
    python3 bedrock_cli.py anim-validate ghost.animation.json --geo ghost.geo.json
    python3 bedrock_cli.py scaffold-pack ./MyPack --name ghost --namespace wiki --geo-id geometry.ghost

Run `python3 bedrock_cli.py <command> --help` for per-command options.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import uuid
from pathlib import Path

# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

def die(msg: str) -> "SystemExit":
    print(f"error: {msg}", file=sys.stderr)
    return SystemExit(2)


def load_json(path: str | Path) -> dict:
    p = Path(path)
    if not p.exists():
        raise die(f"no such file: {p}")
    try:
        with p.open(encoding="utf-8") as fh:
            return json.load(fh)
    except json.JSONDecodeError as exc:
        raise die(f"{p}: invalid JSON ({exc})")


def save_json(path: str | Path, data: dict) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent="\t", ensure_ascii=False)
        fh.write("\n")
    print(f"wrote {p}")


def clean(v):
    """Round to 4 dp; collapse integral floats to int (16.0 -> 16)."""
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        r = round(float(v), 4)
        return int(r) if r == int(r) else r
    return v


def clean_vec(vec):
    return [clean(x) for x in vec]


def parse_vec(s: str, n: int, what: str = "vector") -> list[float]:
    parts = [p.strip() for p in str(s).split(",")]
    if len(parts) != n:
        raise die(f"{what} needs {n} comma-separated numbers, got {s!r}")
    try:
        return [float(p) for p in parts]
    except ValueError:
        raise die(f"{what} must be numeric, got {s!r}")


def parse_vec3(s: str, what: str = "vector") -> list[float]:
    return parse_vec(s, 3, what)


def parse_vec2(s: str, what: str = "vector") -> list[float]:
    return parse_vec(s, 2, what)


def fmt(vec) -> str:
    return ",".join(str(clean(x)) for x in vec)


# --------------------------------------------------------------------------
# Geometry access
# --------------------------------------------------------------------------

GEO_KEY = "minecraft:geometry"
FACES = ("north", "south", "east", "west", "up", "down")


def geo_entries(data: dict) -> list[dict]:
    """Normalise the (possibly dict-shaped, pre-1.16) geometry list."""
    raw = data.get(GEO_KEY)
    if raw is None:
        raise die(f"not a Bedrock geometry file: missing {GEO_KEY!r} (has: {', '.join(data) or 'nothing'})")
    if isinstance(raw, dict):
        return [raw]
    if isinstance(raw, list) and raw:
        return raw
    raise die(f"{GEO_KEY} is empty or malformed")


def first_geo(data: dict) -> dict:
    return geo_entries(data)[0]


def find_bone(geo: dict, name: str) -> dict:
    for bone in geo.get("bones", []):
        if bone.get("name") == name:
            return bone
    names = ", ".join(b.get("name", "?") for b in geo.get("bones", []))
    raise die(f"bone {name!r} not found (bones: {names or 'none'})")


def cube_at(bone: dict, index: int) -> dict:
    cubes = bone.get("cubes", [])
    if not (0 <= index < len(cubes)):
        raise die(f"bone {bone.get('name')!r} has cubes 0..{len(cubes) - 1}, not {index}")
    return cubes[index]


def box_uv_rects(size, uv):
    """Bedrock box-UV layout: return {face: (u, v, w, h)} for a cube.

    Layout (u,v = box origin, w/dx, h/dy, d/dz):
        row 1 (height d):        [up][down]
        row 2 (height h): [west][north][east][south]
    """
    dx, dy, dz = size
    u, v = uv
    return {
        "up":    (u + dz,            v,      dx, dz),
        "down":  (u + dz + dx,       v,      dx, dz),
        "west":  (u,                 v + dz, dz, dy),
        "north": (u + dz,            v + dz, dx, dy),
        "east":  (u + dz + dx,       v + dz, dz, dy),
        "south": (u + 2 * dz + dx,   v + dz, dx, dy),
    }


def box_uv_footprint(size):
    dx, dy, dz = size
    return (2 * dx + 2 * dz, dy + dz)


# --------------------------------------------------------------------------
# Templates
# --------------------------------------------------------------------------

def _bone(name, pivot, parent=None, cubes=None, rotation=None, mirror=False):
    b = {"name": name, "pivot": clean_vec(pivot)}
    if parent:
        b["parent"] = parent
    if rotation:
        b["rotation"] = clean_vec(rotation)
    if mirror:
        b["mirror"] = True
    if cubes:
        b["cubes"] = cubes
    return b


def _cube(origin, size, uv=None, pivot=None, rotation=None, inflate=None, mirror=False):
    c = {"origin": clean_vec(origin), "size": clean_vec(size)}
    if pivot is not None:
        c["pivot"] = clean_vec(pivot)
    if rotation:
        c["rotation"] = clean_vec(rotation)
    if inflate:
        c["inflate"] = clean(inflate)
    if mirror:
        c["mirror"] = True
    if uv is not None:
        c["uv"] = clean_vec(uv)
    return c


def template_geo(identifier: str, tex_w: int, tex_h: int, template: str) -> dict:
    desc = {
        "identifier": identifier,
        "texture_width": tex_w,
        "texture_height": tex_h,
        "visible_bounds_width": 2,
        "visible_bounds_height": 2,
        "visible_bounds_offset": [0, 1, 0],
    }
    if template == "blank":
        bones = [_bone("root", [0, 0, 0])]
    elif template == "humanoid":
        bones = [
            _bone("root", [0, 0, 0]),
            _bone("body", [0, 12, 0], "root",
                  [_cube([-4, 12, -2], [8, 12, 4], uv=[16, 16])]),
            _bone("head", [0, 24, 0], "body",
                  [_cube([-4, 24, -4], [8, 8, 8], uv=[0, 0])]),
            _bone("leftArm", [5, 22, 0], "body",
                  [_cube([5, 10, -2], [3, 12, 4], uv=[40, 16])]),
            _bone("rightArm", [-5, 22, 0], "body",
                  [_cube([-8, 10, -2], [3, 12, 4], uv=[32, 48])]),
            _bone("leftLeg", [2, 12, 0], "root",
                  [_cube([0, 0, -2], [4, 12, 4], uv=[16, 48])]),
            _bone("rightLeg", [-2, 12, 0], "root",
                  [_cube([-4, 0, -2], [4, 12, 4], uv=[0, 48])]),
        ]
    elif template == "ghost":
        desc.update({
            "visible_bounds_width": 3,
            "visible_bounds_height": 3.5,
            "visible_bounds_offset": [0, 1.25, 0],
        })
        bones = [
            _bone("root", [0, 3, 0]),
            _bone("body", [0, 4.625, 0], "root", [
                _cube([-4, 6, -4], [8, 10, 8], uv=[0, 20]),
                _cube([-4, 3, -4], [8, 3, 4], uv=[0, 54]),    # skirt front/back rows
                _cube([-3, 3, -3], [6, 3, 6], uv=[24, 54]),   # inner skirt
            ]),
            _bone("head", [0, 16, 0], "body",
                  [_cube([-5, 16, -5], [10, 10, 10], uv=[0, 0])]),
            _bone("leftArm", [4.6, 15.5, 0.5], "body",
                  [_cube([4.1, 7, -1], [3, 9, 3], uv=[32, 32])]),
            _bone("rightArm", [-4.5, 15.5, 0.5], "body",
                  [_cube([-7.1, 7, -1], [3, 9, 3], uv=[32, 20])]),
        ]
    else:
        raise die(f"unknown template {template!r} (blank | humanoid | ghost)")
    return {
        "format_version": "1.21.0",
        GEO_KEY: [{"description": desc, "bones": bones}],
    }


# --------------------------------------------------------------------------
# Geometry commands
# --------------------------------------------------------------------------

def cmd_new_geo(args) -> int:
    if Path(args.out).exists() and not args.force:
        raise die(f"{args.out} exists (use --force to overwrite)")
    identifier = args.id or "geometry." + Path(args.out).stem.replace("-", "_")
    data = template_geo(identifier, args.tex_w, args.tex_h, args.template)
    save_json(args.out, data)
    n = len(first_geo(data)["bones"])
    print(f"template={args.template} identifier={identifier} bones={n}")
    return 0


def cmd_info(args) -> int:
    data = load_json(args.file)
    if GEO_KEY in data:
        geo = first_geo(data)
        desc = geo.get("description", {})
        bones = geo.get("bones", [])
        cubes = sum(len(b.get("cubes", [])) for b in bones)
        print(f"geometry : {desc.get('identifier', '(no identifier)')}")
        print(f"format   : {data.get('format_version')}")
        print(f"texture  : {desc.get('texture_width')}x{desc.get('texture_height')}")
        print(f"bounds   : w={desc.get('visible_bounds_width')} h={desc.get('visible_bounds_height')} "
              f"offset={desc.get('visible_bounds_offset')}")
        print(f"bones    : {len(bones)}  cubes: {cubes}")
        for b in bones:
            print(f"  {b.get('name')} parent={b.get('parent', '-')} "
                  f"pivot={b.get('pivot')} cubes={len(b.get('cubes', []))}")
    elif "animations" in data:
        anims = data["animations"]
        print(f"animations: {len(anims)} (format_version {data.get('format_version')})")
        for name, anim in anims.items():
            bones = anim.get("bones", {})
            print(f"  {name} loop={anim.get('loop')} length={anim.get('animation_length')} bones={len(bones)}")
    else:
        print(f"unrecognised Bedrock JSON (top-level keys: {', '.join(data) or 'empty'})")
        return 1
    return 0


def cmd_list_bones(args) -> int:
    geo = first_geo(load_json(args.file))
    for b in geo.get("bones", []):
        print(f"{b.get('name')}\tparent={b.get('parent', '-')}\tpivot={fmt(b.get('pivot', []))}\tcubes={len(b.get('cubes', []))}")
    return 0


def cmd_add_bone(args) -> int:
    data = load_json(args.file)
    geo = first_geo(data)
    names = [b.get("name") for b in geo.get("bones", [])]
    if args.name in names:
        raise die(f"bone {args.name!r} already exists")
    if args.parent and args.parent not in names:
        raise die(f"parent bone {args.parent!r} not found (bones: {', '.join(names)})")
    bone = _bone(args.name, parse_vec3(args.pivot, "--pivot"), args.parent,
                 rotation=parse_vec3(args.rotation, "--rotation") if args.rotation else None,
                 mirror=args.mirror)
    geo.setdefault("bones", []).append(bone)
    save_json(args.file, data)
    print(f"added bone {args.name} pivot={fmt(bone['pivot'])} parent={args.parent or '-'}")
    return 0


def cmd_add_cube(args) -> int:
    data = load_json(args.file)
    geo = first_geo(data)
    bone = find_bone(geo, args.bone)
    cube = _cube(
        parse_vec3(args.origin, "--origin"),
        parse_vec3(args.size, "--size"),
        uv=parse_vec2(args.uv, "--uv") if args.uv else None,
        pivot=parse_vec3(args.cube_pivot, "--cube-pivot") if args.cube_pivot else None,
        rotation=parse_vec3(args.rotation, "--rotation") if args.rotation else None,
        inflate=args.inflate,
        mirror=args.mirror,
    )
    if any(x <= 0 for x in cube["size"]):
        raise die(f"cube size must be > 0 on every axis, got {cube['size']}")
    bone.setdefault("cubes", []).append(cube)
    save_json(args.file, data)
    print(f"added cube #{len(bone['cubes']) - 1} to {args.bone}: origin={fmt(cube['origin'])} size={fmt(cube['size'])}")
    return 0


def cmd_set_uv(args) -> int:
    data = load_json(args.file)
    geo = first_geo(data)
    cube = cube_at(find_bone(geo, args.bone), args.index)
    if args.per_face:
        spec = load_json(args.per_face)
        bad = set(spec) - set(FACES)
        if bad:
            raise die(f"unknown face(s) {sorted(bad)}; valid: {', '.join(FACES)}")
        cube["uv"] = spec
    else:
        cube["uv"] = clean_vec(parse_vec2(args.uv, "--uv"))
    save_json(args.file, data)
    print(f"cube {args.bone}[{args.index}] uv = {cube['uv']}")
    return 0


def cmd_transform_cube(args) -> int:
    data = load_json(args.file)
    geo = first_geo(data)
    cube = cube_at(find_bone(geo, args.bone), args.index)
    if args.move:
        d = parse_vec3(args.move, "--move")
        cube["origin"] = clean_vec([o + m for o, m in zip(cube["origin"], d)])
    if args.set_origin:
        cube["origin"] = clean_vec(parse_vec3(args.set_origin, "--set-origin"))
    if args.set_size:
        cube["size"] = clean_vec(parse_vec3(args.set_size, "--set-size"))
    if args.grow:
        g = args.grow
        cube["origin"] = clean_vec([o - g for o in cube["origin"]])
        cube["size"] = clean_vec([s + 2 * g for s in cube["size"]])
    if args.rotation:
        cube["rotation"] = clean_vec(parse_vec3(args.rotation, "--rotation"))
    if args.cube_pivot:
        cube["pivot"] = clean_vec(parse_vec3(args.cube_pivot, "--cube-pivot"))
    if args.inflate is not None:
        if args.inflate == 0:
            cube.pop("inflate", None)
        else:
            cube["inflate"] = clean(args.inflate)
    save_json(args.file, data)
    print(f"cube {args.bone}[{args.index}]: origin={fmt(cube['origin'])} size={fmt(cube['size'])}")
    return 0


def _mirror_cube(cube: dict) -> None:
    """Mirror about x=0 in model space; flipped UVs via Bedrock mirror flag."""
    x, y, z = cube["origin"]
    dx = cube["size"][0]
    cube["origin"] = clean_vec([-x - dx, y, z])
    if "pivot" in cube:
        px, py, pz = cube["pivot"]
        cube["pivot"] = clean_vec([-px, py, pz])
    cube["mirror"] = True


def cmd_mirror(args) -> int:
    data = load_json(args.file)
    geo = first_geo(data)
    bone = find_bone(geo, args.bone)
    if args.index is not None:
        _mirror_cube(cube_at(bone, args.index))
        print(f"mirrored cube {args.bone}[{args.index}]")
    else:
        for cube in bone.get("cubes", []):
            _mirror_cube(cube)
        px, py, pz = bone.get("pivot", [0, 0, 0])
        bone["pivot"] = clean_vec([-px, py, pz])
        bone["mirror"] = True
        print(f"mirrored bone {args.bone} ({len(bone.get('cubes', []))} cubes, pivot x -> {-px:g})")
    save_json(args.file, data)
    return 0


def cmd_rename_bone(args) -> int:
    data = load_json(args.file)
    geo = first_geo(data)
    bone = find_bone(geo, args.old)
    if any(b.get("name") == args.new for b in geo.get("bones", [])):
        raise die(f"bone {args.new!r} already exists")
    bone["name"] = args.new
    fixed = 0
    for b in geo.get("bones", []):
        if b.get("parent") == args.old:
            b["parent"] = args.new
            fixed += 1
    save_json(args.file, data)
    print(f"renamed {args.old} -> {args.new} (updated {fixed} child parent(s); "
          f"remember to rename it in .animation.json files too)")
    return 0


def cmd_delete_bone(args) -> int:
    data = load_json(args.file)
    geo = first_geo(data)
    find_bone(geo, args.name)
    children = [b["name"] for b in geo.get("bones", []) if b.get("parent") == args.name]
    if children and not args.cascade:
        raise die(f"{args.name!r} has child bones {children}; reparent them or pass --cascade")
    doomed = {args.name}
    if args.cascade:
        changed = True
        while changed:
            changed = False
            for b in geo.get("bones", []):
                if b.get("parent") in doomed and b["name"] not in doomed:
                    doomed.add(b["name"])
                    changed = True
    geo["bones"] = [b for b in geo["bones"] if b["name"] not in doomed]
    save_json(args.file, data)
    print(f"deleted bone(s): {', '.join(sorted(doomed))}")
    return 0


def cmd_delete_cube(args) -> int:
    data = load_json(args.file)
    geo = first_geo(data)
    bone = find_bone(geo, args.bone)
    cube_at(bone, args.index)
    bone["cubes"].pop(args.index)
    if not bone["cubes"]:
        bone.pop("cubes", None)
    save_json(args.file, data)
    print(f"deleted cube {args.bone}[{args.index}]")
    return 0


def cmd_auto_uv(args) -> int:
    data = load_json(args.file)
    geo = first_geo(data)
    desc = geo.get("description", {})
    tex_w = args.tex_w or desc.get("texture_width", 16)
    tex_h = args.tex_h or desc.get("texture_height", 16)

    jobs = []  # (footprint_h, footprint_w, bone_name, index, cube)
    for bone in geo.get("bones", []):
        for i, cube in enumerate(bone.get("cubes", [])):
            if isinstance(cube.get("uv"), dict) and not args.force:
                print(f"skip {bone['name']}[{i}]: per-face UV (use --force to replace with box UV)")
                continue
            if cube.get("uv") is not None and not args.force:
                continue
            w, h = box_uv_footprint(cube["size"])
            jobs.append((h, w, bone["name"], i, cube))
    if not jobs:
        print("nothing to do: every cube already has box UV (use --force to redo)")
        return 0

    jobs.sort(key=lambda j: (-j[0], -j[1]))  # tallest first: simple shelf packing
    x = y = shelf_h = 0.0
    for h, w, bname, i, cube in jobs:
        if x + w > tex_w:
            x = 0
            y += shelf_h
            shelf_h = 0
        if x + w > tex_w or y + h > tex_h:
            raise die(f"UV atlas overflow: {bname}[{i}] footprint {w:g}x{h:g} does not fit "
                      f"{tex_w}x{tex_h} texture at ({x:g},{y:g}). Raise --tex-w/--tex-h "
                      f"or give the cube an explicit --uv.")
        cube["uv"] = clean_vec([x, y])
        print(f"  {bname}[{i}] size={fmt(cube['size'])} footprint={w:g}x{h:g} uv={clean(x)},{clean(y)}")
        x += w
        shelf_h = max(shelf_h, h)
    save_json(args.file, data)
    print(f"auto-UV done ({len(jobs)} cubes, texture {tex_w}x{tex_h})")
    return 0


# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------

def _is_num3(v) -> bool:
    return isinstance(v, list) and len(v) == 3 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v)


def _is_num2(v) -> bool:
    return isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v)


def validate_geo(data: dict) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warns: list[str] = []
    if GEO_KEY not in data:
        return [f"missing top-level {GEO_KEY!r}"], warns
    for gi, geo in enumerate(geo_entries(data)):
        where = f"geometry[{gi}]"
        desc = geo.get("description", {})
        ident = desc.get("identifier", "")
        if not ident:
            errors.append(f"{where}: description.identifier is missing")
        elif not re.fullmatch(r"[a-z0-9_]+(\.[a-z0-9_]+)+", ident):
            warns.append(f"{where}: identifier {ident!r} should look like 'geometry.<name>' (lowercase)")
        tex_w, tex_h = desc.get("texture_width"), desc.get("texture_height")
        if not (isinstance(tex_w, (int, float)) and isinstance(tex_h, (int, float))):
            warns.append(f"{where}: texture_width/height not set; UV bounds cannot be checked")
            tex_w = tex_h = None
        vbw = desc.get("visible_bounds_width")
        if vbw is None:
            warns.append(f"{where}: visible_bounds_width missing (entity may be culled/invisible at some angles)")

        bones = geo.get("bones", [])
        if not bones:
            errors.append(f"{where}: no bones")
        names = [b.get("name") for b in bones]
        if len(names) != len(set(names)):
            dupes = sorted({n for n in names if names.count(n) > 1})
            errors.append(f"{where}: duplicate bone name(s): {', '.join(map(str, dupes))}")
        known = set(names)

        parent_of = {}
        for bone in bones:
            bname = bone.get("name", "?")
            parent_of[bname] = bone.get("parent")
            if bone.get("parent") is not None and bone["parent"] not in known:
                errors.append(f"{where}: bone {bname!r} parent {bone['parent']!r} does not exist")
            if "pivot" in bone and not _is_num3(bone["pivot"]):
                errors.append(f"{where}: bone {bname!r} pivot must be [x, y, z] numbers")
            if "rotation" in bone and not _is_num3(bone["rotation"]):
                errors.append(f"{where}: bone {bname!r} rotation must be [x, y, z] numbers")
            for ci, cube in enumerate(bone.get("cubes", [])):
                cw = f"{where}: cube {bname}[{ci}]"
                if not _is_num3(cube.get("origin")):
                    errors.append(f"{cw}: origin must be [x, y, z] numbers")
                if not _is_num3(cube.get("size")):
                    errors.append(f"{cw}: size must be [x, y, z] numbers")
                elif any(s <= 0 for s in cube["size"]):
                    errors.append(f"{cw}: size must be > 0 on every axis, got {cube['size']}")
                if "rotation" in cube and not _is_num3(cube["rotation"]):
                    errors.append(f"{cw}: rotation must be [x, y, z] numbers")
                if "pivot" in cube and not _is_num3(cube["pivot"]):
                    errors.append(f"{cw}: pivot must be [x, y, z] numbers")
                uv = cube.get("uv")
                if uv is None:
                    warns.append(f"{cw}: no UV mapping (face may render with missing texture)")
                elif isinstance(uv, list):
                    if not _is_num2(uv):
                        errors.append(f"{cw}: box UV must be [u, v] numbers")
                    elif tex_w is not None and _is_num3(cube.get("size")):
                        fw, fh = box_uv_footprint(cube["size"])
                        if uv[0] < 0 or uv[1] < 0 or uv[0] + fw > tex_w or uv[1] + fh > tex_h:
                            errors.append(f"{cw}: box UV at {uv} with footprint {fw:g}x{fh:g} "
                                          f"exceeds texture {tex_w}x{tex_h}")
                elif isinstance(uv, dict):
                    for face, fuv in uv.items():
                        if face not in FACES:
                            errors.append(f"{cw}: unknown face {face!r} in per-face UV")
                            continue
                        fu = fuv.get("uv")
                        fs = fuv.get("uv_size", [0, 0])
                        if not _is_num2(fu) or not _is_num2(fs):
                            errors.append(f"{cw}.{face}: uv/uv_size must be [u, v] numbers")
                        elif tex_w is not None and (fu[0] < 0 or fu[1] < 0 or fu[0] + abs(fs[0]) > tex_w or fu[1] + abs(fs[1]) > tex_h):
                            errors.append(f"{cw}.{face}: UV rect at {fu} size {fs} exceeds texture {tex_w}x{tex_h}")
                else:
                    errors.append(f"{cw}: uv must be [u, v] (box) or an object of faces")

        # Cycle check on the parent chain.
        for name in known:
            seen, cur = set(), name
            while cur is not None:
                if cur in seen:
                    errors.append(f"{where}: bone parent cycle involving {name!r}")
                    break
                seen.add(cur)
                cur = parent_of.get(cur)
    return errors, warns


def cmd_validate(args) -> int:
    data = load_json(args.file)
    errors, warns = validate_geo(data)
    for w in warns:
        print(f"WARN  {w}")
    for e in errors:
        print(f"ERROR {e}")
    if errors:
        print(f"FAILED: {len(errors)} error(s), {len(warns)} warning(s) in {args.file}")
        return 1
    print(f"OK: {args.file} is valid ({len(warns)} warning(s))")
    return 0


# --------------------------------------------------------------------------
# .bbmodel <-> .geo.json conversion (subset: cube elements + groups)
# --------------------------------------------------------------------------

def _det_uuid(key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "bedrock-cli:" + key))


def bbmodel_to_geo(data: dict) -> tuple[dict, list[str]]:
    warns: list[str] = []
    res = data.get("resolution", {})
    tex_w = res.get("width", 16)
    tex_h = res.get("height", 16)
    ident_raw = str(data.get("model_identifier") or data.get("name") or "model")
    clean_ident = re.sub(r"[^a-z0-9_.]+", "_", ident_raw.lower()).strip("_.")
    ident = clean_ident if clean_ident.startswith("geometry.") else "geometry." + clean_ident

    elements = {}
    for el in data.get("elements", []):
        if el.get("type", "cube") != "cube":
            warns.append(f"skipped non-cube element {el.get('name')!r} (type={el.get('type')!r}); "
                         "meshes are not supported headlessly yet")
            continue
        elements[el["uuid"]] = el

    bones: list[dict] = []

    def face_uvs(el) -> dict | None:
        faces = el.get("faces", {})
        out = {}
        for face in FACES:
            f = faces.get(face)
            if not f or f.get("texture") is None or "uv" not in f:
                continue
            u1, v1, u2, v2 = f["uv"]
            entry = {"uv": clean_vec([u1, v1]), "uv_size": clean_vec([u2 - u1, v2 - v1])}
            if f.get("rotation"):
                entry["uv_rotation"] = int(f["rotation"])
            out[face] = entry
        return out or None

    def element_cube(el) -> dict:
        frm, to = el["from"], el["to"]
        cube = _cube(frm, [to[i] - frm[i] for i in range(3)])
        if el.get("rotation"):
            cube["rotation"] = clean_vec(el["rotation"])
            cube["pivot"] = clean_vec(el.get("origin", [0, 0, 0]))
        if el.get("inflate"):
            cube["inflate"] = clean(el["inflate"])
        fuv = face_uvs(el)
        if fuv:
            cube["uv"] = fuv
        return cube

    def walk(node, parent_name):
        if isinstance(node, str):  # bare element uuid above any group
            el = elements.get(node)
            if el is None:
                warns.append(f"element uuid {node} in outliner not found in elements; skipped")
                return
            bones.append(_bone(parent_name or "root", el.get("origin", [0, 0, 0]),
                               cubes=[element_cube(el)]))
            return
        gname = node.get("name", "group")
        gbone = {"name": gname, "pivot": clean_vec(node.get("origin", [0, 0, 0]))}
        if parent_name:
            gbone["parent"] = parent_name
        if node.get("rotation"):
            gbone["rotation"] = clean_vec(node["rotation"])
        if node.get("mirror_uv"):
            gbone["mirror"] = True
        bones.append(gbone)
        cubes = []
        for child in node.get("children", []):
            if isinstance(child, str):
                el = elements.get(child)
                if el is None:
                    warns.append(f"{gname}: element uuid {child} missing; skipped")
                    continue
                cubes.append(element_cube(el))
            else:
                walk(child, gname)
        if cubes:
            gbone["cubes"] = cubes

    seen_root = False
    for item in data.get("outliner", []):
        if isinstance(item, str):
            el = elements.get(item)
            if el is None:
                continue
            if not seen_root:
                bones.insert(0, _bone("root", [0, 0, 0]))
                seen_root = True
            bones[0].setdefault("cubes", []).append(element_cube(el))
        else:
            walk(item, None)
    if not bones:
        bones = [_bone("root", [0, 0, 0])]

    print("\n".join(f"WARN  {w}" for w in warns) or "converted all elements", file=sys.stderr)
    geo = {
        "format_version": "1.21.0",
        GEO_KEY: [{
            "description": {
                "identifier": ident,
                "texture_width": tex_w,
                "texture_height": tex_h,
                "visible_bounds_width": 2,
                "visible_bounds_height": 2,
                "visible_bounds_offset": [0, 1, 0],
            },
            "bones": bones,
        }],
    }
    # Tighten visible bounds from actual extents (in blocks: 16 units = 1).
    xs, ys, zs = [], [], []
    for b in bones:
        for c in b.get("cubes", []):
            for i, acc in enumerate((xs, ys, zs)):
                acc.append(c["origin"][i])
                acc.append(c["origin"][i] + c["size"][i])
    if xs:
        desc = geo[GEO_KEY][0]["description"]
        desc["visible_bounds_width"] = clean(max(1.0, (max(xs) - min(xs)) / 16))
        desc["visible_bounds_height"] = clean(max(1.0, (max(ys) - min(ys)) / 16))
        desc["visible_bounds_offset"] = [clean((max(xs) + min(xs)) / 32), clean(max(ys) / 16), clean((max(zs) + min(zs)) / 32)]
    return geo, warns


def geo_to_bbmodel(data: dict) -> dict:
    geo = first_geo(data)
    desc = geo.get("description", {})
    elements = []
    groups = {}
    order = []

    def bone_group(bone) -> dict:
        g = groups.get(bone["name"])
        if g is None:
            g = {"name": bone.get("name", "group"), "origin": bone.get("pivot", [0, 0, 0]),
                 "uuid": _det_uuid(f"group:{bone.get('name')}"), "children": []}
            if bone.get("mirror"):
                g["mirror_uv"] = True
            if bone.get("rotation"):
                g["rotation"] = bone["rotation"]
            groups[bone["name"]] = g
            order.append(g)
        return g

    for bone in geo.get("bones", []):
        g = bone_group(bone)
        for ci, cube in enumerate(bone.get("cubes", [])):
            origin, size = cube["origin"], cube["size"]
            to = [origin[i] + size[i] for i in range(3)]
            el_uuid = _det_uuid(f"cube:{bone.get('name')}[{ci}]@{origin}+{size}")
            faces = {}
            uv = cube.get("uv")
            rects: dict[str, tuple] = {}
            if isinstance(uv, list):
                # box_uv_rects gives (u, v, w, h); normalise to corners.
                rects = {f: (u, v, u + w, v + h) for f, (u, v, w, h) in box_uv_rects(size, uv).items()}
            elif isinstance(uv, dict):
                for face, fuv in uv.items():
                    if _is_num2(fuv.get("uv")):
                        su = fuv.get("uv_size", size)
                        rects[face] = (fuv["uv"][0], fuv["uv"][1],
                                       fuv["uv"][0] + su[0], fuv["uv"][1] + su[1])
            for face in FACES:
                if face in rects:
                    u1, v1, u2, v2 = rects[face]
                    faces[face] = {"uv": clean_vec([u1, v1, u2, v2]), "texture": 0}
                else:
                    faces[face] = {"uv": [0, 0, 0, 0], "texture": None}
            el = {
                "name": f"{bone.get('name')}_cube_{ci}",
                "box_uv": isinstance(uv, list),
                "rescale": False,
                "locked": False,
                "render_order": "default",
                "allow_mirror_modeling": True,
                "from": clean_vec(origin), "to": clean_vec(to),
                "autouv": 0, "color": ci % 8,
                "origin": cube.get("pivot", bone.get("pivot", [0, 0, 0])),
                "faces": faces, "type": "cube", "uuid": el_uuid,
            }
            if cube.get("rotation"):
                el["rotation"] = cube["rotation"]
            if cube.get("inflate"):
                el["inflate"] = cube["inflate"]
            elements.append(el)
            g["children"].append(el_uuid)

    roots = []
    for bone in geo.get("bones", []):
        g = bone_group(bone)
        parent = bone.get("parent")
        if parent and parent in groups:
            pg = bone_group(next(b for b in geo["bones"] if b["name"] == parent))
            if g not in pg["children"]:
                pg["children"].append(g)
        else:
            roots.append(g)

    ident = desc.get("identifier", "geometry.model")
    return {
        "meta": {"format_version": "4.10", "model_format": "bedrock_entity", "box_uv": False},
        "name": ident.split(".")[-1],
        "model_identifier": ident,
        "parent": "",
        "ambientocclusion": True,
        "visible_box": [1, 1, 1],
        "variable_placeholders": "",
        "variable_language": "molang",
        "timeline_setups": [],
        "resolution": {"width": desc.get("texture_width", 16), "height": desc.get("texture_height", 16)},
        "elements": elements,
        "outliner": roots,
        "textures": [],
    }


def cmd_bbmodel_to_geo(args) -> int:
    geo, _ = bbmodel_to_geo(load_json(args.file))
    save_json(args.out, geo)
    errors, warns = validate_geo(geo)
    for w in warns:
        print(f"WARN  {w}")
    for e in errors:
        print(f"ERROR {e}")
    print("converted geometry is valid" if not errors else "converted geometry has ERRORS (see above)")
    return 1 if errors else 0


def cmd_geo_to_bbmodel(args) -> int:
    data = load_json(args.file)
    errors, _ = validate_geo(data)
    if errors:
        for e in errors:
            print(f"ERROR {e}", file=sys.stderr)
        raise die("refusing to convert an invalid geometry file")
    save_json(args.out, geo_to_bbmodel(data))
    print("open it in Blockbench (File > Open Model) or re-export with bbmodel-to-geo")
    return 0


# --------------------------------------------------------------------------
# Animation commands
# --------------------------------------------------------------------------

ANIM_CHANNELS = ("rotation", "position", "scale")
ANIM_KEY = "animations"


def cmd_new_anim(args) -> int:
    if Path(args.out).exists() and not args.force:
        raise die(f"{args.out} exists (use --force to overwrite)")
    ident = args.id or "animation." + Path(args.out).stem.replace("-", "_") + ".idle"
    anim: dict = {}
    if args.loop:
        anim["loop"] = True
    elif args.hold:
        anim["loop"] = "hold_on_last_frame"
    if args.length:
        anim["animation_length"] = clean(args.length)
    if args.lerp:
        anim["lerp_mode"] = args.lerp
    save_json(args.out, {"format_version": "1.10.0", ANIM_KEY: {ident: anim}})
    print(f"created {ident} loop={anim.get('loop')} length={anim.get('animation_length')}")
    return 0


def _anim_entry(data: dict, name: str | None) -> tuple[str, dict]:
    anims = data.get(ANIM_KEY)
    if not isinstance(anims, dict) or not anims:
        raise die(f"not an animation file: missing/empty {ANIM_KEY!r}")
    if name:
        if name not in anims:
            raise die(f"animation {name!r} not found (have: {', '.join(anims)})")
        return name, anims[name]
    if len(anims) > 1:
        raise die(f"multiple animations ({', '.join(anims)}); pass --name")
    return next(iter(anims.items()))


def cmd_anim_add_keyframe(args) -> int:
    data = load_json(args.file)
    name, anim = _anim_entry(data, args.name)
    if args.channel not in ANIM_CHANNELS:
        raise die(f"--channel must be one of {', '.join(ANIM_CHANNELS)}")
    if args.molang is not None:
        value = args.molang
    else:
        value = clean_vec(parse_vec3(args.value, "--value"))
    key = str(clean(args.time))
    channel = anim.setdefault("bones", {}).setdefault(args.bone, {}).setdefault(args.channel, {})
    channel[key] = value
    # Keep keyframes in time order so the file reads naturally.
    anim["bones"][args.bone][args.channel] = dict(sorted(channel.items(), key=lambda kv: float(kv[0])))
    length = anim.get("animation_length")
    if length is None or args.time > float(length):
        anim["animation_length"] = clean(args.time)
        print(f"note: animation_length set to {clean(args.time)}")
    save_json(args.file, data)
    print(f"{name}: {args.bone}.{args.channel} @ {key}s = {value}")
    return 0


def cmd_anim_list(args) -> int:
    data = load_json(args.file)
    for name, anim in (data.get(ANIM_KEY) or {}).items():
        print(f"{name} loop={anim.get('loop')} length={anim.get('animation_length')}")
        for bone, channels in anim.get("bones", {}).items():
            for ch, keys in channels.items():
                times = ", ".join(str(k) for k in keys)
                print(f"  {bone}.{ch}: [{times}]")
    return 0


def validate_anim(data: dict, geo_data: dict | None) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warns: list[str] = []
    anims = data.get(ANIM_KEY)
    if not isinstance(anims, dict) or not anims:
        return [f"missing/empty {ANIM_KEY!r}"], warns
    known_bones = None
    if geo_data is not None:
        known_bones = {b.get("name") for b in first_geo(geo_data).get("bones", [])}
    for name, anim in anims.items():
        if not re.fullmatch(r"[a-z0-9_.]+", name or ""):
            warns.append(f"{name!r}: animation id should be like 'animation.<entity>.<action>'")
        loop = anim.get("loop")
        if loop not in (True, False, None, "hold_on_last_frame"):
            errors.append(f"{name}: loop must be true/false/'hold_on_last_frame', got {loop!r}")
        length = anim.get("animation_length")
        max_t = 0.0
        for bone, channels in anim.get("bones", {}).items():
            if known_bones is not None and bone not in known_bones:
                errors.append(f"{name}: bone {bone!r} is not in the geometry (rename it there, or fix the animation)")
            if not isinstance(channels, dict):
                errors.append(f"{name}.{bone}: expected an object of channels")
                continue
            for ch, keys in channels.items():
                if ch not in ANIM_CHANNELS:
                    errors.append(f"{name}.{bone}: unknown channel {ch!r} (valid: {', '.join(ANIM_CHANNELS)})")
                    continue
                if not isinstance(keys, dict) or not keys:
                    errors.append(f"{name}.{bone}.{ch}: no keyframes")
                    continue
                for t, v in keys.items():
                    try:
                        ft = float(t)
                    except (TypeError, ValueError):
                        errors.append(f"{name}.{bone}.{ch}: time {t!r} is not a number")
                        continue
                    if ft < 0:
                        errors.append(f"{name}.{bone}.{ch}: negative time {t}")
                    max_t = max(max_t, ft)
                    ok = (isinstance(v, str) and v.strip() != "") or _is_num3(v) \
                        or (isinstance(v, dict) and (_is_num3(v.get("post")) or isinstance(v.get("post"), str)))
                    if not ok:
                        errors.append(f"{name}.{bone}.{ch} @ {t}: value must be [x, y, z] numbers, a Molang string, or a keyframe object with 'post'")
        if length is None:
            warns.append(f"{name}: no animation_length (defaults to last keyframe)")
        elif float(length) < max_t:
            errors.append(f"{name}: keyframe at {max_t:g}s exceeds animation_length {length}")
    return errors, warns


def cmd_anim_validate(args) -> int:
    data = load_json(args.file)
    geo_data = load_json(args.geo) if args.geo else None
    errors, warns = validate_anim(data, geo_data)
    for w in warns:
        print(f"WARN  {w}")
    for e in errors:
        print(f"ERROR {e}")
    if errors:
        print(f"FAILED: {len(errors)} error(s), {len(warns)} warning(s) in {args.file}")
        return 1
    print(f"OK: {args.file} is valid ({len(warns)} warning(s))")
    return 0


# --------------------------------------------------------------------------
# Pack scaffolding
# --------------------------------------------------------------------------

def _manifest(name: str, kind: str, deps=()) -> dict:
    base = _det_uuid(f"manifest:{name}:{kind}")
    man = {
        "format_version": 2,
        "header": {
            "description": f"{name} ({kind} pack)",
            "name": name,
            "uuid": base,
            "version": [1, 0, 0],
            "min_engine_version": [1, 21, 0],
        },
        "modules": [{
            "description": f"{name} ({kind} module)",
            "type": "resources" if kind == "resource" else "data",
            "uuid": str(uuid.uuid5(uuid.NAMESPACE_URL, f"bedrock-cli:module:{name}:{kind}")),
            "version": [1, 0, 0],
        }],
    }
    if deps:
        man["dependencies"] = [{"uuid": d, "version": [1, 0, 0]} for d in deps]
    return man


def cmd_scaffold_pack(args) -> int:
    ns = args.namespace
    root = Path(args.out)
    rp, bp = root / "RP", root / "BP"
    bp_man = _manifest(args.name, "behavior")
    rp_man = _manifest(args.name, "resource", deps=[bp_man["header"]["uuid"]])
    save_json(bp / "manifest.json", bp_man)
    save_json(rp / "manifest.json", rp_man)

    desc: dict = {
        "identifier": f"{ns}:{args.name}",
        "materials": {"default": "entity_alphatest"},
        "textures": {"default": f"textures/entity/{args.name}"},
        "geometry": {"default": args.geo_id},
        "render_controllers": ["controller.render.default"],
    }
    if args.anim_id:
        desc["animations"] = {"idle": args.anim_id}
        desc["scripts"] = {"animate": ["idle"]}
    entity = {"format_version": "1.10.0",
              "minecraft:entity": {"description": desc}}
    save_json(rp / "entity" / f"{args.name}.entity.json", entity)

    if args.geo_file:
        src = Path(args.geo_file)
        if not src.exists():
            raise die(f"--geo-file not found: {src}")
        save_json(rp / "models" / "entity" / f"{args.name}.geo.json", load_json(src))
    if args.anim_file:
        src = Path(args.anim_file)
        if not src.exists():
            raise die(f"--anim-file not found: {src}")
        save_json(rp / "animations" / f"{args.name}.animation.json", load_json(src))
    (rp / "textures" / "entity").mkdir(parents=True, exist_ok=True)
    print(f"pack scaffolded at {root} (RP + BP). Add a PNG at RP/textures/entity/{args.name}.png,")
    print("then zip RP+BP (or use a development pack) and test with /summon or your entity def.")
    return 0


# --------------------------------------------------------------------------
# CLI wiring
# --------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="bedrock_cli.py",
        description="Headless Blockbench-style modeling for Minecraft Bedrock (pure stdlib).")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, helptext):
        sp = sub.add_parser(name, help=helptext)
        return sp

    sp = add("new-geo", "create a geometry file from a template (blank|humanoid|ghost)")
    sp.add_argument("out")
    sp.add_argument("--id", help="geometry identifier (default geometry.<filename>)")
    sp.add_argument("--template", default="blank", choices=["blank", "humanoid", "ghost"])
    sp.add_argument("--tex-w", type=int, default=64)
    sp.add_argument("--tex-h", type=int, default=64)
    sp.add_argument("--force", action="store_true")
    sp.set_defaults(fn=cmd_new_geo)

    for name, fn, helptext in [
        ("info", cmd_info, "summarise a .geo.json or .animation.json file"),
        ("list-bones", cmd_list_bones, "list bones of a geometry file"),
        ("validate", cmd_validate, "validate a geometry file (exit 1 on errors)"),
    ]:
        sp = add(name, helptext)
        sp.add_argument("file")
        sp.set_defaults(fn=fn)

    sp = add("add-bone", "add a bone to a geometry file")
    sp.add_argument("file")
    sp.add_argument("--name", required=True)
    sp.add_argument("--parent")
    sp.add_argument("--pivot", required=True, help="x,y,z")
    sp.add_argument("--rotation", help="x,y,z degrees")
    sp.add_argument("--mirror", action="store_true")
    sp.set_defaults(fn=cmd_add_bone)

    sp = add("add-cube", "add a cube to a bone")
    sp.add_argument("file")
    sp.add_argument("--bone", required=True)
    sp.add_argument("--origin", required=True, help="x,y,z lower corner")
    sp.add_argument("--size", required=True, help="x,y,z extents (>0)")
    sp.add_argument("--uv", help="x,y box-UV origin (or run auto-uv later)")
    sp.add_argument("--cube-pivot", help="x,y,z (needed when --rotation is used)")
    sp.add_argument("--rotation", help="x,y,z degrees")
    sp.add_argument("--inflate", type=float)
    sp.add_argument("--mirror", action="store_true")
    sp.set_defaults(fn=cmd_add_cube)

    sp = add("set-uv", "set a cube's UV (box via --uv, or per-face via --per-face faces.json)")
    sp.add_argument("file")
    sp.add_argument("--bone", required=True)
    sp.add_argument("--index", type=int, default=0)
    sp.add_argument("--uv", help="x,y box-UV origin")
    sp.add_argument("--per-face", help="JSON file: {north:{uv:[..],uv_size:[..]}, ...}")
    sp.set_defaults(fn=cmd_set_uv)

    sp = add("transform-cube", "move/resize/rotate/inflate a cube in place")
    sp.add_argument("file")
    sp.add_argument("--bone", required=True)
    sp.add_argument("--index", type=int, default=0)
    sp.add_argument("--move", help="dx,dy,dz delta added to origin")
    sp.add_argument("--set-origin", help="x,y,z absolute")
    sp.add_argument("--set-size", help="x,y,z absolute")
    sp.add_argument("--grow", type=float, help="inflate by this amount on all sides")
    sp.add_argument("--rotation", help="x,y,z degrees")
    sp.add_argument("--cube-pivot", help="x,y,z")
    sp.add_argument("--inflate", type=float, help="set Bedrock inflate (0 removes it)")
    sp.set_defaults(fn=cmd_transform_cube)

    sp = add("mirror", "mirror a cube (--index) or a whole bone about x=0")
    sp.add_argument("file")
    sp.add_argument("--bone", required=True)
    sp.add_argument("--index", type=int)
    sp.set_defaults(fn=cmd_mirror)

    sp = add("rename-bone", "rename a bone and fix all child parent references")
    sp.add_argument("file")
    sp.add_argument("--old", required=True)
    sp.add_argument("--new", required=True)
    sp.set_defaults(fn=cmd_rename_bone)

    sp = add("delete-bone", "delete a bone (needs --cascade if it has children)")
    sp.add_argument("file")
    sp.add_argument("--name", required=True)
    sp.add_argument("--cascade", action="store_true")
    sp.set_defaults(fn=cmd_delete_bone)

    sp = add("delete-cube", "delete a cube by bone + index")
    sp.add_argument("file")
    sp.add_argument("--bone", required=True)
    sp.add_argument("--index", type=int, default=0)
    sp.set_defaults(fn=cmd_delete_cube)

    sp = add("auto-uv", "shelf-pack box UVs for cubes that lack one")
    sp.add_argument("file")
    sp.add_argument("--tex-w", type=int)
    sp.add_argument("--tex-h", type=int)
    sp.add_argument("--force", action="store_true", help="redo UVs even where set")
    sp.set_defaults(fn=cmd_auto_uv)

    sp = add("bbmodel-to-geo", "convert a Blockbench .bbmodel (cubes/groups) to Bedrock .geo.json")
    sp.add_argument("file")
    sp.add_argument("out")
    sp.set_defaults(fn=cmd_bbmodel_to_geo)

    sp = add("geo-to-bbmodel", "convert a Bedrock .geo.json to a .bbmodel you can open in Blockbench")
    sp.add_argument("file")
    sp.add_argument("out")
    sp.set_defaults(fn=cmd_geo_to_bbmodel)

    sp = add("new-anim", "create an .animation.json file")
    sp.add_argument("out")
    sp.add_argument("--id", help="animation id (default animation.<filename>.idle)")
    sp.add_argument("--length", type=float)
    sp.add_argument("--loop", action="store_true", help="loop: true")
    sp.add_argument("--hold", action="store_true", help="loop: hold_on_last_frame")
    sp.add_argument("--lerp", choices=["linear", "catmullrom"])
    sp.add_argument("--force", action="store_true")
    sp.set_defaults(fn=cmd_new_anim)

    sp = add("anim-add-keyframe", "add a keyframe to an animation")
    sp.add_argument("file")
    sp.add_argument("--name", help="animation id (needed if the file has several)")
    sp.add_argument("--bone", required=True)
    sp.add_argument("--channel", required=True, choices=list(ANIM_CHANNELS))
    sp.add_argument("--time", required=True, type=float)
    sp.add_argument("--value", help="x,y,z numbers")
    sp.add_argument("--molang", help="Molang expression string instead of numbers")
    sp.set_defaults(fn=cmd_anim_add_keyframe)

    sp = add("anim-list", "list animations, bones, channels and keyframe times")
    sp.add_argument("file")
    sp.set_defaults(fn=cmd_anim_list)

    sp = add("anim-validate", "validate an animation file (optionally against a geometry file)")
    sp.add_argument("file")
    sp.add_argument("--geo", help="geometry file to check bone names against")
    sp.set_defaults(fn=cmd_anim_validate)

    sp = add("scaffold-pack", "create a minimal RP+BP pack skeleton (manifests + entity stub)")
    sp.add_argument("out", help="output directory")
    sp.add_argument("--name", required=True, help="entity/pack short name, e.g. ghost")
    sp.add_argument("--namespace", default="wiki")
    sp.add_argument("--geo-id", required=True, help="e.g. geometry.ghost")
    sp.add_argument("--anim-id", help="e.g. animation.ghost.idle")
    sp.add_argument("--geo-file", help="copy this .geo.json into RP/models/entity/")
    sp.add_argument("--anim-file", help="copy this .animation.json into RP/animations/")
    sp.set_defaults(fn=cmd_scaffold_pack)

    return p


_VALUE_FLAGS = {
    "--pivot", "--rotation", "--origin", "--size", "--uv", "--cube-pivot",
    "--move", "--set-origin", "--set-size", "--value", "--grow", "--inflate",
    "--time", "--tex-w", "--tex-h", "--index", "--name", "--id", "--parent",
    "--bone", "--channel", "--molang", "--length", "--old", "--new",
    "--namespace", "--geo-id", "--anim-id", "--geo-file", "--anim-file",
    "--geo", "--per-face", "--template", "--lerp",
}


def _normalize_argv(argv):
    """Model coordinates are often negative (e.g. --origin -2,0,-2), which
    argparse would read as a flag. Rewrite `--flag -1,2,3` as `--flag=-1,2,3`."""
    out, i = [], 0
    argv = list(argv)
    while i < len(argv):
        tok = argv[i]
        if tok in _VALUE_FLAGS and i + 1 < len(argv):
            nxt = argv[i + 1]
            if len(nxt) > 1 and nxt[0] == "-" and (nxt[1].isdigit() or nxt[1] == "."):
                out.append(f"{tok}={nxt}")
                i += 2
                continue
        out.append(tok)
        i += 1
    return out


def main(argv=None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    args = build_parser().parse_args(_normalize_argv(argv))
    try:
        return args.fn(args)
    except BrokenPipeError:
        return 1


if __name__ == "__main__":
    sys.exit(main())
