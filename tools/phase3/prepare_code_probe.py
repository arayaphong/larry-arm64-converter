"""Prepare an isolated Unity project with migrated C# sources, no game scenes open."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

from compile_probe import (
    PLUGINS, VERSION, WINDOWS_BRIDGE, SOCIAL_PLUGIN, SOCIAL_SOURCES,
    UNITY_GENERATED_ASSEMBLY_INFO, UNITY_GENERATED_ASSEMBLY_INFO_CONTENTS,
    migration_sources, source_inventory,
)
from player_assets import install_player_assets, read_icon
from social_assets import clean_assets
from social_scenes import HEADER as UNITY_HEADER, clean_scenes
from shader_repair import repair_shaders


STOREFRONT = Path("Resources/storefrontprefabs")
STOREFRONT_NULL_SCRIPTS = {
    "cart_item": 19, "product": 10, "product_landscape": 10,
    "product_portrait": 10, "storefrontui": 256, "summary_item": 6,
}


def exclude_storefront(assets):
    """Remove only the audited, unbound mail-order UI from the staging copy."""
    folder = assets / STOREFRONT
    folder_meta = folder.with_suffix(".meta")
    prefabs = [folder / f"{name}.prefab" for name in STOREFRONT_NULL_SCRIPTS]
    metas = [path.with_suffix(".prefab.meta") for path in prefabs]
    if not folder.is_dir() or set(folder.iterdir()) != set(prefabs + metas):
        raise ValueError("Unexpected storefront inventory")
    guids = set()
    for meta in [folder_meta, *metas]:
        ids = re.findall(r"^guid: ([0-9a-f]{32})$", meta.read_text(encoding="utf-8-sig"), re.M)
        if len(ids) != 1 or ids[0] in guids:
            raise ValueError(f"Invalid storefront metadata: {meta.name}")
        guids.add(ids[0])
    for path in prefabs:
        data = path.read_bytes()
        scripts = re.findall(rb"(?m)^ +m_Script: *([^\r\n]*)", data)
        count = STOREFRONT_NULL_SCRIPTS[path.stem]
        if scripts != [b"{fileID: 0}"] * count or data.count(b"--- !u!114 ") != count:
            raise ValueError(f"Unexpected storefront scripts: {path.name}")
    for path in prefabs + metas:
        path.unlink()
    folder.rmdir()
    folder_meta.unlink()
    return guids


def resolve_mesh_names(assets):
    """Keep both meshes when Unity compares their paths case-insensitively."""
    folder = assets / "Mesh"
    moves = {}
    for name, other in (("cloud1", "Cloud1"), ("cloud2", "Cloud2"), ("Streetlamp", "StreetLamp")):
        source = folder / f"{name}.asset"
        sibling = folder / f"{other}.asset"
        if not source.exists() or not sibling.exists():
            continue
        target = folder / f"{name}_legacy.asset"
        if (source.samefile(sibling) or not source.with_suffix(".asset.meta").is_file()
                or not sibling.with_suffix(".asset.meta").is_file()
                or target.exists() or target.with_suffix(".asset.meta").exists()):
            raise ValueError(f"Cannot safely disambiguate {source.name} and {sibling.name}")
        moves[source] = target
    for source, target in moves.items():
        source.rename(target)
        source.with_suffix(".asset.meta").rename(target.with_suffix(".asset.meta"))
    return {src.name: dst.name for src, dst in moves.items()}


def restore_scene_tags(project, export):
    """Restore tags needed by the menu, player, and exterior click handlers."""
    relative = Path("ProjectSettings/TagManager.asset")
    source = (export / relative).read_bytes()
    settings = project / relative
    data = settings.read_bytes()
    tags = (b"MenuObject", b"UIManager", b"PlayerWalkArea", b"WalkTransition", b"Larry", b"Backdrop")
    if any(b"  - " + tag not in source.splitlines() for tag in tags):
        raise ValueError("missing original scene tags")
    if data.splitlines().count(b"  tags: []") != 1:
        raise ValueError("expected the template's empty tag list")
    newline = b"\r\n" if b"\r\n" in data else b"\n"
    replacement = b"  tags:" + b"".join(newline + b"  - " + tag for tag in tags)
    settings.write_bytes(data.replace(b"  tags: []", replacement, 1))


def defer_thug_agent(assets):
    """Let NPCThug.Start position and enable its agent once the scene has a NavMesh."""
    scene = assets / "Scenes/Room170MuggersAlley.unity"
    meta = assets / "Scripts/Assembly-CSharp/NPCThug.cs.meta"
    guid, = re.findall(r"^guid: ([a-f0-9]{32})$", meta.read_text(encoding="utf-8"), re.MULTILINE)
    text = scene.read_bytes().decode("utf-8")
    headers = list(UNITY_HEADER.finditer(text))
    docs = {}
    for index, header in enumerate(headers):
        kind, local_id = map(int, header.groups())
        if local_id in docs:
            raise ValueError("duplicate Room170 local ID")
        end = headers[index + 1].start() if index + 1 < len(headers) else len(text)
        docs[local_id] = kind, header.end(), end

    # Pin the audited local IDs and both ends of the references before editing one byte.
    expected = {
        9: (1, "GameObject:", "  m_Name: ThugNavAgent", "  - 195: {fileID: 310}", "  m_IsActive: 1"),
        20: (1, "GameObject:", "  m_Name: ThugSpawnPoint"),
        310: (195, "NavMeshAgent:", "  m_GameObject: {fileID: 9}", "  m_Enabled: 1"),
        392: (114, "MonoBehaviour:", "  m_Enabled: 1", "  m_ThugScript: {fileID: 9}",
              f"  m_Script: {{fileID: 11500000, guid: {guid}, type: 3}}",
              "  m_NavAgent: {fileID: 310}", "  m_SpawnPoint: {fileID: 20}"),
    }
    if sum(kind == 195 for kind, _, _ in docs.values()) != 1:
        raise ValueError("expected one Room170 NavMeshAgent")
    for local_id, (kind, *fields) in expected.items():
        actual, start, end = docs.get(local_id, (None, 0, 0))
        keys = tuple(field.partition(":")[0] + ":" for field in fields)
        matches = [line for line in text[start:end].splitlines() if line.startswith(keys)]
        if actual != kind or sorted(matches) != sorted(fields):
            raise ValueError(f"unexpected Room170 agent wiring at {local_id}")
    _, start, end = docs[310]
    agent = text[start:end].replace("  m_Enabled: 1", "  m_Enabled: 0", 1)
    scene.write_bytes((text[:start] + agent + text[end:]).encode("utf-8"))


def restore_scene_materials(assets):
    """Restore the menu, age verification, credits, and bar materials in the staged project."""
    # Local IDs from Resources/unity_builtin_extra in 6000.3.28f1. A name lookup
    # can resolve to the exporter's opaque placeholder instead of the built-in.
    builtin = "0000000000000000f000000000000000"
    edits = {}
    # Material, texture, exported shader, built-in shader, and source alpha.
    # Keep changes local to these materials, never replace a shared placeholder globally.
    pairs = [
        ("MainMenuLogoMat", "larry-logo_Credits-3", None, None, True),
        # The exported "Unlit/Texture" placeholder actually uses Lambert lighting.
        ("AgeVerificationBGSmallMat", "form-desk-paper-small", "Unlit-Normal", 10752, False),
        ("AgeVerificationBGLargeMat", "form-desk-paper-large", "Unlit-Normal", 10752, False),
        ("FX_BlowingPaper", "FX_BlowingPaper", "Mobile-Particle-Alpha", 10721, True),
    ]
    for room in ("BarExterior", "BarInterior"):
        for layer, shader, shader_id, alpha in (
            ("Background", "Unlit-Normal", 10752, False),
            ("Alpha", "Particle Alpha Blend", 203, True),
            ("Additive", "Particle Add", 200, False),
        ):
            pairs.append((room + layer, room + layer, shader, shader_id, alpha))
    for name in ("MainMenuBackground", "CreditsBackground"):
        pairs.append((name + "_mat", name, "Unlit-Normal", 10752, False))
    for name in ("MainMenuAlpha", "MainMenuAlpha2", "MainMenuAlpha3",
                 "CreditsAlpha", "CreditsAlpha2", "CreditsWindowBlink"):
        pairs.append((name + "_mat", name, "Particle Alpha Blend", 203, True))
    for name in ("LarryIdleA1Mat", "LarryIdleB1Mat", "LarryIdleC1Mat", "LarryIdleD1Mat",
                 "LarryWalkBack1Mat", "LarryWalkSideB1Mat", "LarryReactToPee1Mat", "LarrySitStool1Mat"):
        pairs.append((name, name, "Alpha-Diffuse", 10750, True))

    for mat, texture, shader, shader_id, alpha in pairs:
        material = assets / "Material" / f"{mat}.mat"
        texture_meta = assets / "Texture2D" / f"{texture}.png.meta"
        meta = texture_meta.read_bytes()
        texture_guid, = re.findall(rb"^guid: ([a-f0-9]{32})\r?$", meta, re.MULTILINE)
        data = material.read_bytes()
        if b"m_Texture: {fileID: 2800000, guid: " + texture_guid + b", type: 3}" not in data:
            raise ValueError(f"unexpected texture in {material.name}")
        if shader:
            shader_meta = assets / "Shader" / f"{shader}.shader.meta"
            shader_guid, = re.findall(rb"^guid: ([a-f0-9]{32})\r?$", shader_meta.read_bytes(), re.MULTILINE)
            old = b"m_Shader: {fileID: 4800000, guid: " + shader_guid + b", type: 3}"
            if data.count(old) != 1:
                raise ValueError(f"unexpected shader in {material.name}")
            new = f"m_Shader: {{fileID: {shader_id}, guid: {builtin}, type: 0}}".encode()
            edits[material] = data.replace(old, new)
        if alpha:
            # Legacy ATC imports can discard the alpha channel even when the PNG has one.
            fixed, count = re.subn(rb"^  alphaUsage: [01](?=\r?$)", b"  alphaUsage: 1", meta, flags=re.MULTILINE)
            if count != 1:
                raise ValueError(f"unexpected alpha setting in {texture_meta.name}")
            if meta != fixed:
                edits[texture_meta] = fixed
    for path, data in edits.items():
        path.write_bytes(data)


def removed_script_guids(export):
    # Only scripts with serialized identities have metadata in the verified export.
    guids = set()
    plugin = Path("Assets/Plugins") / f"{SOCIAL_PLUGIN}.dll"
    for source in (*SOCIAL_SOURCES, plugin):
        meta = (export / source).with_suffix(source.suffix + ".meta")
        if source.parent.name in {"Twitter", "TwitterWindows", "MiniJSON", "NativeDialogModes"} and not meta.exists():
            continue
        if not meta.is_file():
            raise ValueError(f"missing metadata for removed script or plugin: {source}")
        matches = re.findall(r"^guid: ([a-f0-9]{32})$", meta.read_text(encoding="utf-8"), re.MULTILINE)
        if len(matches) != 1 or matches[0] in guids:
            raise ValueError(f"invalid or duplicate removed GUID in {meta}")
        guids.add(matches[0])
    return guids


def check_removed_services(assets, removed):
    """Reject stale source overlays, serialized references and leftover SDK files."""
    markers = (b"facebook", b"twitter", b"tweet", b"fbcdn", b"twimg", b"fbconnected",
               b"fbsettings", b"shareautomatic", b"share_new", b"sharebuttonpressed")
    excluded = {guid.encode("ascii") for guid in removed}
    for path in assets.rglob("*"):
        relative = path.relative_to(assets)
        name = relative.as_posix().lower().encode()
        if any(marker in name for marker in markers):
            raise ValueError(f"unexpected social asset: {relative}")
        if not path.is_file() or path.suffix in {".mp3", ".wav", ".png"}:
            continue
        data = path.read_bytes().lower()
        if path.suffix == ".cs" and relative.parts[0] != "Editor" and STOREFRONT.name.encode() in data:
            raise ValueError(f"remaining storefront reference in {relative}")
        if any(marker in data for marker in markers) or (
            path.suffix == ".cs" and re.search(rb"\bfb\b", data)
        ) or (
            path.suffix == ".dll" and any(marker.decode().encode("utf-16le") in data for marker in markers)
        ):
            raise ValueError(f"remaining social integration in {relative}")
        if excluded.intersection(re.findall(rb"guid:\s*([a-f0-9]{32})", data)):
            raise ValueError(f"removed GUID referenced by {relative}")


def prepare(source_project, export, syntax_overlay, out, *, xapk=None):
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

    sources = migration_sources(export, source_inventory(export))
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

    plugin_files = []
    for name in PLUGINS:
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

    navigation = Path("Assets/Scripts/SceneNavigation.cs")
    player_sources = sorted([path.relative_to(export).as_posix() for group in sources.values() for path in group]
                            + [navigation.as_posix()])
    plan = {
        "unityVersion": VERSION,
        "buildSceneCount": 0,
        "sourceFiles": player_sources,
        "sourceFileCount": len(player_sources),
        "excludedSources": sorted(path.as_posix() for path in
                                  (WINDOWS_BRIDGE, UNITY_GENERATED_ASSEMBLY_INFO, *SOCIAL_SOURCES)),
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
        assets = staging / "Assets"
        plan["renamedMeshes"] = resolve_mesh_names(assets)
        restore_scene_tags(staging, export)
        restore_scene_materials(assets)
        removed = removed_script_guids(export) | clean_assets(assets)
        changed = clean_scenes(assets, removed)
        plan["cleanedScenesAndPrefabs"] = sorted(map(str, changed))
        shutil.copy2(editor_probe, staging / "Assets/Editor/AssetProbe.cs")
        shutil.copy2(Path(__file__).with_name("NavigationAudit.cs"), assets / "Editor/NavigationAudit.cs")
        install_player_assets(assets, read_icon(assets, xapk))
        (staging / navigation).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(__file__).with_name(navigation.name), staging / navigation)
        for relative, chosen, meta in source_plan:
            target = staging / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(chosen, target)
            if meta is not None:
                shutil.copy2(meta, target.with_name(target.name + ".meta"))

        defer_thug_agent(assets)

        for source, meta in plugin_files:
            relative = source.relative_to(export)
            target = staging / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            shutil.copy2(meta, target.with_name(target.name + ".meta"))

        storefront_guids = exclude_storefront(assets)
        plan["excludedResources"] = [
            f"{STOREFRONT.name}/{name}" for name in sorted(STOREFRONT_NULL_SCRIPTS)
        ]
        check_removed_services(assets, removed | storefront_guids)
        plan["shaderRepair"] = repair_shaders(assets)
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
    parser.add_argument("--xapk", type=Path, help="original Larry XAPK for the launcher icon")
    args = parser.parse_args()
    result = prepare(args.source_project, args.export, args.syntax_overlay, args.out, xapk=args.xapk)
    print(f"Prepared private Unity code-import project: {result['sourceFileCount']} C# sources, "
          f"{len(result['plugins'])} compatible plugin references, no scenes.")
