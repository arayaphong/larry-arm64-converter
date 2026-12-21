"""Prepare an isolated Unity project with migrated C# sources, no game scenes open."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

from compile_probe import (
    ASSEMBLIES, FIRSTPASS, PLUGINS, VERSION, WINDOWS_BRIDGE, WINDOWS_PLUGIN,
    UNITY_GENERATED_ASSEMBLY_INFO, UNITY_GENERATED_ASSEMBLY_INFO_CONTENTS,
    exclude_windows_bridge, source_inventory,
)


def prepare(source_project, export, syntax_overlay, out):
    source_project, export, syntax_overlay = (
        path.resolve(strict=True) for path in (source_project, export, syntax_overlay)
    )
    out = out.resolve()
    if any(out.is_relative_to(path) or path.is_relative_to(out)
           for path in (source_project, export, syntax_overlay)):
        raise ValueError("the new project must be separate from all source inputs")
    if out.exists():
        raise FileExistsError(f"refusing to overwrite an existing project: {out}")
    staging = out.with_name(out.name + ".staging")
    if staging.exists():
        raise FileExistsError(f"refusing to overwrite an incomplete staging project: {staging}")
    version = (source_project / "ProjectSettings/ProjectVersion.txt").read_text(
        encoding="utf-8"
    ).splitlines()[0]
    if version != f"m_EditorVersion: {VERSION}":
        raise ValueError(f"wrong Unity template version: {version}")
    build_settings = (source_project / "ProjectSettings/EditorBuildSettings.asset").read_text(
        encoding="utf-8"
    )
    if not re.search(r"(?m)^\s*m_Scenes:\s*\[\s*\]\s*$", build_settings):
        raise ValueError("the isolated project must have no build scenes")

    template_code = {
        path.relative_to(source_project / "Assets").as_posix()
        for path in (source_project / "Assets").rglob("*")
        if path.is_file() and path.suffix in {".cs", ".dll"}
    }
    if template_code - {"Editor/AssetProbe.cs"}:
        raise ValueError("the starting project already contains recovered executable code")
    editor_probe = Path(__file__).with_name("AssetProbe.cs")
    if not editor_probe.is_file() or editor_probe.is_symlink():
        raise ValueError("the Editor audit tool must not be a symlink")
    editor_probe = editor_probe.resolve(strict=True)
    template_probe = source_project / "Assets/Editor/AssetProbe.cs"
    if (not template_probe.is_file() or template_probe.is_symlink()
            or not template_probe.with_name(template_probe.name + ".meta").is_file()):
        raise ValueError("the starting project must preserve the Editor audit tool GUID")
    if any(path.is_symlink() for path in source_project.rglob("*")):
        raise ValueError("the starting project contains symlinks")

    sources = exclude_windows_bridge(export, source_inventory(export))
    assembly_info = export / UNITY_GENERATED_ASSEMBLY_INFO
    if assembly_info not in sources["Assembly-UnityScript"]:
        raise ValueError(f"expected Unity-generated assembly version source: {assembly_info}")
    if assembly_info.read_bytes() != UNITY_GENERATED_ASSEMBLY_INFO_CONTENTS:
        raise ValueError("the assembly version file differs from the verified Unity-generated metadata")
    sources = {
        group: [path for path in files if path != assembly_info]
        for group, files in sources.items()
    }
    expected_sources = {
        path.relative_to(export) for group in sources.values() for path in group
    }
    code = syntax_overlay / "Assets"
    overlay_sources = {path for path in code.rglob("*.cs")} if code.is_dir() else set()
    if any(path.is_symlink() for path in code.rglob("*")):
        raise ValueError("the syntax overlay contains symlinks")
    if {path.relative_to(syntax_overlay) for path in overlay_sources} - expected_sources:
        raise ValueError("the syntax overlay contains unexpected source files")
    if WINDOWS_BRIDGE in expected_sources:
        raise ValueError("the Windows-only bridge was not excluded")

    source_plan = []
    for sources_in_group in sources.values():
        for source in sources_in_group:
            relative = source.relative_to(export)
            migration = syntax_overlay / relative
            chosen = migration if migration.is_file() else source
            meta = source.with_name(source.name + ".meta")
            if (source.is_symlink() or meta.is_symlink() or (meta.exists() and not meta.is_file())
                    or not chosen.is_file() or chosen.is_symlink()):
                raise ValueError(f"symlinked or invalid recovered source/meta: {relative}")
            source_plan.append((relative, chosen, meta if meta.is_file() else None))

    plugins = [name for name in PLUGINS if name != WINDOWS_PLUGIN]
    plugin_files = []
    for name in plugins:
        source = export / "Assets/Plugins" / (name + ".dll")
        meta = source.with_name(source.name + ".meta")
        if (not source.is_file() or source.is_symlink() or
                not meta.is_file() or meta.is_symlink()):
            raise ValueError(f"missing reviewed plugin and metadata: {source}")
        relative = source.relative_to(export)
        if ((source_project / relative).exists()
                or (source_project / relative).with_name(source.name + ".meta").exists()):
            raise ValueError(f"plugin path already exists in the starting project: {relative}")
        plugin_files.append((source, meta))

    player_sources = sorted(path.relative_to(export).as_posix() for group in sources.values() for path in group)
    plan = {
        "unityVersion": VERSION,
        "buildSceneCount": 0,
        "sourceFiles": player_sources,
        "sourceFileCount": len(player_sources),
        "excludedSources": [WINDOWS_BRIDGE.as_posix(), UNITY_GENERATED_ASSEMBLY_INFO.as_posix()],
        "plugins": [
            {"path": source.relative_to(export).as_posix(),
             "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}
            for source, _ in plugin_files
        ],
    }
    staging.mkdir(mode=0o700)
    try:
        for folder in ("ProjectSettings", "Packages", "Assets"):
            shutil.copytree(source_project / folder, staging / folder)
        shutil.copy2(editor_probe, staging / "Assets/Editor/AssetProbe.cs")
        for relative, chosen, meta in source_plan:
            target = staging / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(chosen, target)
            if meta is not None:
                shutil.copy2(meta, target.with_name(target.name + ".meta"))

        for source, meta in plugin_files:
            relative = source.relative_to(export)
            target = staging / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            shutil.copy2(meta, target.with_name(target.name + ".meta"))

        with (staging / "code-import-plan.json").open("x", encoding="utf-8") as file:
            json.dump(plan, file, indent=2)
            file.write("\n")
        staging.rename(out)
    except Exception:
        shutil.rmtree(staging)
        raise
    return plan


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("source-project", "export", "syntax-overlay", "out"):
        parser.add_argument("--" + arg, required=True, type=Path)
    args = parser.parse_args()
    result = prepare(args.source_project, args.export, args.syntax_overlay, args.out)
    print(f"Prepared private Unity code-import project: {result['sourceFileCount']} C# sources, "
          f"{len(result['plugins'])} compatible plugin references, no scenes.")
