"""Restore verified Unity 4 paths and the shared material in a new private export copy."""

import argparse
from contextlib import closing
from filecmp import cmp
from pathlib import Path, PurePosixPath
import json
import shutil
import sqlite3
from textwrap import indent
from uuid import NAMESPACE_URL, uuid5

import yaml

from audit_export import (
    BUILTIN_GUIDS, DOCUMENT, MATERIAL_PROPERTIES, Project, compare_values, documents,
    resource_keys, scene_index,
)
from export_project import project_root
from index_assets import load_file, resolve, target_name


RESOURCES = PurePosixPath("Assets/Resources")
SHARED_MATERIAL = ("sharedassets7.assets", 2)
MATERIAL_ID = 2100000
MATERIAL_PATH = f"Assets/Material/Recovered-{Path(SHARED_MATERIAL[0]).stem}-{SHARED_MATERIAL[1]}.mat"
REDIRECT = {"fileID": "10302", "guid": BUILTIN_GUIDS["Resources/unity_builtin_extra"], "type": "0"}


def relative_path(text):
    path = PurePosixPath(text)
    if "\\" in text or "\x00" in text or any(part in {"", ".", ".."} for part in text.split("/")):
        raise ValueError(f"unsafe relative Unity path: {text!r}")
    return path


def resource_copy_plan(project, rows):
    sources = set()
    destinations = set()
    plan = []
    for row in rows:
        if row["status"] in {"exact", "case_changed"}:
            source = row["targetPath"]
        elif row["status"] == "missing_key" and row.get("candidatePayloadMatches") is True:
            source = row["candidateTrimmedPath"]
        else:
            raise ValueError(f"no verified export asset for ResourceManager key {row['key']!r}")
        old = relative_path(source)
        if not old.is_relative_to(RESOURCES) or not old.suffix:
            raise ValueError(f"invalid Resources export file: {source!r}")
        new = (RESOURCES / (relative_path(row["key"]).as_posix() + old.suffix)).as_posix()
        for src, dst in ((source, new), (source + ".meta", new + ".meta")):
            if src not in project.files or src in sources or dst.casefold() in destinations:
                raise ValueError(f"missing or colliding Resources asset/meta: {src!r} -> {dst!r}")
            plan.append((src, dst))
            sources.add(src)
            destinations.add(dst.casefold())
    prefix = RESOURCES.as_posix() + "/"
    if {path for path in project.files if path.startswith(prefix)} != sources:
        raise ValueError("Resources inventory does not match the verified asset/meta pairs")
    for _, dst in plan:
        if any(parent.as_posix().casefold() in destinations for parent in PurePosixPath(dst).parents):
            raise ValueError(f"Resources destination has a file as an ancestor: {dst!r}")
    return plan


def render_material(value, shader):
    expected = {key: value[key] for key in ("m_Name", "m_ShaderKeywords", "m_CustomRenderQueue")}
    expected["m_Shader"] = shader
    if set(value["m_SavedProperties"]) != set(MATERIAL_PROPERTIES):
        raise ValueError("unexpected source material saved properties")
    head = {"serializedVersion": 3, "m_ObjectHideFlags": 0, "m_PrefabParentObject": {"fileID": 0},
            "m_PrefabInternal": {"fileID": 0}, **expected}
    expected["m_SavedProperties"] = {}
    text = f"%YAML 1.1\n%TAG !u! tag:unity3d.com,2011:\n--- !u!21 &{MATERIAL_ID}\n"
    text += yaml.safe_dump({"Material": head}, sort_keys=False, allow_unicode=True)
    text += "  m_SavedProperties:\n    serializedVersion: 2\n"
    for key in MATERIAL_PROPERTIES:
        entries = []
        for name, prop in value["m_SavedProperties"][key]:
            if key == "m_TexEnvs":
                if prop["m_Texture"]["m_PathID"] != 0:
                    raise ValueError("repair expected a null source material texture")
                prop = {**prop, "m_Texture": {"fileID": 0}}
            entries.append({"first": name, "second": prop})
        expected["m_SavedProperties"][key] = entries
        text += f"    {key}:" + ("\n" if entries else " {}\n")
        for entry in entries:
            text += indent(yaml.safe_dump({"data": entry}, sort_keys=False, allow_unicode=True), "      ")
    return text, expected


def flow_pointer(pointer):
    return "{fileID: %(fileID)s, guid: %(guid)s, type: %(type)s}" % pointer


def patch_material_slots(text, exported, anchors, replacement):
    headers = list(DOCUMENT.finditer(text))
    parts = []
    previous = 0
    patched = set()
    for i, header in enumerate(headers):
        local_id = int(header[2])
        if local_id not in anchors:
            continue
        slots = anchors[local_id]
        class_id, fields = exported[local_id]
        materials = fields["m_Materials"]
        old = flow_pointer(REDIRECT)
        end = headers[i + 1].start() if i + 1 < len(headers) else len(text)
        body = text[header.end():end]
        if (class_id != 23 or [j for j, ptr in enumerate(materials) if ptr == REDIRECT] != slots
                or body.count(old) != len(slots)):
            raise ValueError(f"material redirect does not match original renderer slots: {local_id}")
        parts.extend((text[previous:header.end()], body.replace(old, flow_pointer(replacement))))
        previous = end
        patched.add(local_id)
    if patched != anchors.keys():
        raise ValueError("missing exported renderer documents for recovered material")
    return "".join(parts) + text[previous:]


def repair_material(project, data, scenes, objects):
    owner, path_id = SHARED_MATERIAL
    _, file = load_file(data, owner)
    value = file.objects[path_id].read_typetree()
    if objects[SHARED_MATERIAL][1] != "Material":
        raise ValueError("source for the redirected material is not a Material")
    shader_ptr = value["m_Shader"]
    shader_id = shader_ptr["m_PathID"]
    names = {PurePosixPath(c).name: (c,) for c in BUILTIN_GUIDS}
    ids = {c: {i for (name, i), (_, ty) in objects.items() if name == c and ty == "Shader"} for c in BUILTIN_GUIDS}
    container, status = resolve(shader_ptr["m_FileID"], shader_id, owner,
                                [ref.path for ref in file.externals], names, ids)
    if status != "resolved" or container not in BUILTIN_GUIDS:
        raise ValueError("source material shader is not a verified engine shader")
    text, expected = render_material(value, {"fileID": shader_id, "guid": BUILTIN_GUIDS[container], "type": 0})

    guid = uuid5(NAMESPACE_URL, f"larry-arm64-converter:{owner}:{path_id}").hex
    if MATERIAL_PATH in project.files or MATERIAL_PATH in project.path_to_guid or guid in project.guid_to_paths:
        raise ValueError("recovered material output path or GUID already exists")
    replacement = {"fileID": str(MATERIAL_ID), "guid": guid, "type": "2"}
    patched_scenes = {}
    anchor_count = 0
    for scene in scenes:
        _, src = load_file(data, scene["sourceContainer"])
        file_ids = {i for i, ref in enumerate(src.externals, 1)
                    if target_name(ref.path, {owner: (owner,)}) == owner}
        if not file_ids:
            continue
        anchors = {}
        for obj in src.objects.values():
            if obj.class_id == 23:
                slots = [i for i, ptr in enumerate(obj.read_typetree()["m_Materials"])
                         if ptr["m_FileID"] in file_ids and ptr["m_PathID"] == path_id]
                if slots:
                    anchors[obj.path_id] = slots
                    anchor_count += len(slots)
        if anchors:
            path = scene["targetPath"]
            original = project.files[path].read_bytes().decode("utf-8")
            patched_scenes[path] = patch_material_slots(original, project.scene(path), anchors, replacement)
    if not anchor_count:
        raise ValueError("no scene renderer uses the redirected shared material")
    meta = f"fileFormatVersion: 2\nguid: {guid}\nNativeFormatImporter:\n  name: \n  userData: \n"
    return text, meta, expected, patched_scenes, anchor_count


def repair(data, phase1, index, run, out):
    run = run.resolve(strict=True)
    out = out.resolve()
    if out.is_relative_to(run):
        raise ValueError("output must not be inside the original export")
    raw = run / "raw"
    if raw.is_symlink() or (run / "AssetRipper.log").is_symlink() or any(path.is_symlink() for path in raw.rglob("*")):
        raise ValueError("refusing to repair an export with symbolic links")
    project = Project(project_root(raw))
    scenes, scene_order = scene_index(project, phase1)
    if not scene_order or len(scenes) != 51:
        raise ValueError("input does not contain the 51 verified scenes in order")
    with closing(sqlite3.connect(index.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        objects = {(name, path_id): (id_, ty) for name, path_id, id_, ty in db.execute(
            "SELECT container,path_id,class_id,type FROM objects")}
        rows, _ = resource_keys(project, data, db, objects, {})
        plan = resource_copy_plan(project, rows)
        material, meta, expected, patches, anchors = repair_material(project, data, scenes, objects)

    out.mkdir(mode=0o700)
    root = out / "raw" / project.root.relative_to(raw)
    shutil.copytree(raw, out / "raw", ignore=lambda path, _: (
        {"Resources"} if Path(path) == project.root / "Assets" else ())
    )
    shutil.copy2(run / "AssetRipper.log", out / "AssetRipper.log", follow_symlinks=False)
    for src, dst in plan:
        target = root / dst
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(project.files[src], target)
        if not cmp(project.files[src], target, shallow=False):
            raise ValueError(f"Resources copy changed payload or meta: {src!r}")

    material_path = root / MATERIAL_PATH
    material_path.write_text(material, encoding="utf-8")
    (root / (MATERIAL_PATH + ".meta")).write_text(meta, encoding="utf-8")
    class_id, actual = documents(material_path)[MATERIAL_ID]
    if class_id != 21 or compare_values(expected, actual, None):
        raise ValueError("recovered Material does not round-trip to its original fields")
    for path, text in patches.items():
        (root / path).write_bytes(text.encode("utf-8"))
    result = {"resource_asset_meta_pairs": len(rows),
              "resource_paths_changed": sum(src != dst for src, dst in plan) // 2,
              "material_renderer_slots": anchors, "material_scenes": len(patches)}
    (out / "repair.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Verified private export copy: {result}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("data", "phase1", "index", "run", "out"):
        parser.add_argument("--" + arg, required=True, type=Path)
    args = parser.parse_args()
    repair(args.data, args.phase1, args.index, args.run, args.out)


if __name__ == "__main__":
    main()
