"""Prepare a fresh, data-only Unity 6 import probe from an audited export."""

import argparse
import json
from pathlib import Path
import shutil

from repair_prefab import PREFAB


DATA_SUFFIXES = {".anim", ".asset", ".bytes", ".mat", ".mp3", ".png", ".prefab", ".shader", ".txt", ".unity", ".wav"}
CODE_SUFFIXES = {".cs", ".dll"}


def asset_plan(export, overlay):
    assets = export / "Assets"
    if not assets.is_dir() or assets.is_symlink() or any(p.is_symlink() for p in assets.rglob("*")):
        raise ValueError("the audited Assets directory is missing or contains symlinks")
    plan = {}
    excluded = set()
    for path in sorted(assets.rglob("*")):
        if not path.is_file() or path.suffix == ".meta":
            continue
        rel = path.relative_to(export)
        if path.suffix in CODE_SUFFIXES:
            excluded.add(rel)
            continue
        if path.suffix not in DATA_SUFFIXES:
            raise ValueError(f"unreviewed asset type in the export: {rel}")
        source = overlay / rel if rel == PREFAB else path
        meta = source.with_name(source.name + ".meta")
        input_meta = path.with_name(path.name + ".meta")
        if not source.is_file() or not meta.is_file() or source.resolve() != source or meta.resolve() != meta:
            raise ValueError(f"missing or symlinked asset/meta: {rel}")
        if rel == PREFAB and meta.read_bytes() != input_meta.read_bytes():
            raise ValueError("prefab overlay changed the original metadata")
        plan[rel] = source
        plan[rel.with_name(rel.name + ".meta")] = meta
        for parent in path.parents:
            if parent == assets:
                break
            parent_meta = parent.with_name(parent.name + ".meta")
            if parent_meta.is_file():
                plan[parent_meta.relative_to(export)] = parent_meta
    if PREFAB not in plan:
        raise ValueError("the verified prefab overlay is required")
    return plan, excluded


def prepare(template, export, overlay, out):
    template, export, overlay = (p.resolve(strict=True) for p in (template, export, overlay))
    out = out.resolve()
    if any(out.is_relative_to(path) for path in (template, export, overlay)):
        raise ValueError("the probe must be a separate project")
    if any((template / "Assets").iterdir()):
        raise ValueError("only a blank Unity template may seed this probe")
    version = (template / "ProjectSettings/ProjectVersion.txt").read_text(encoding="utf-8").splitlines()[0]
    if version != "m_EditorVersion: 6000.3.28f1":
        raise ValueError(f"wrong Unity template version: {version}")
    plan, excluded = asset_plan(export, overlay)
    out.mkdir(mode=0o700)
    for folder in ("ProjectSettings", "Packages"):
        shutil.copytree(template / folder, out / folder)
    manifest_path = out / "Packages/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["dependencies"]["com.unity.ugui"] = "2.0.0"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for rel, source in plan.items():
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    return len(plan), len(excluded)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("template", "export", "overlay", "out"):
        parser.add_argument("--" + arg, required=True, type=Path)
    args = parser.parse_args()
    copied, excluded = prepare(args.template, args.export, args.overlay, args.out)
    print(f"Prepared data-only import probe: {copied} asset/meta files; excluded {excluded} C# and DLL files.")
