"""Compile recovered Unity scripts with Unity's Roslyn, without importing or executing them."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess


VERSION = "6000.3.28f1"
ASSEMBLIES = {
    "Assembly-UnityScript": Path("Assets/Scripts/Assembly-UnityScript"),
    "Assembly-CSharp-firstpass": Path("Assets/Plugins/Assembly-CSharp-firstpass"),
    "Assembly-CSharp": Path("Assets/Scripts/Assembly-CSharp"),
}
FIRSTPASS = "Assembly-CSharp-firstpass"
PLUGINS = ("GPGSUtils", "ICSharpCode.SharpZipLib", "Ionic.Zlib", "P31RestKit")
WINDOWS_BRIDGE = ASSEMBLIES[FIRSTPASS] / "UniShareWindowsWebview.cs"
WINDOWS_PLUGIN = "UnishareSocketLib"
# The original, unmigrated diagnostic build still needs the old API references.
SOCIAL_PLUGIN = "IFacebook"
SOCIAL_SOURCES = frozenset({
    ASSEMBLIES[FIRSTPASS] / "Twitter.cs",
    *(ASSEMBLIES["Assembly-CSharp"] / f"{name}.cs" for name in (
        "ConsoleBase", "EditorFacebookAccessToken", "FB", "FBAppRequestsFilterGroup", "FBScreen",
        "FBSettings", "GameGroupsConsole", "InteractiveConsole", "MiniJSON/Json",
        "NativeDialogModes/eModes", "TwitterPin", "TwitterPopUp", "newFacebook", "newTwitter",
        "Facebook/AndroidFacebook", "Facebook/AndroidFacebookLoader", "Facebook/CanvasFacebookLoader",
        "Facebook/EditorFacebook", "Facebook/EditorFacebookLoader", "Facebook/IOSFacebook",
        "Facebook/IOSFacebookLoader",
    )),
    *(ASSEMBLIES["Assembly-CSharp"] / folder / f"{name}.cs"
      for folder in ("Twitter", "TwitterWindows")
      for name in ("API", "AccessTokenCallback", "AccessTokenResponse", "PostTweetCallback",
                   "RequestTokenCallback", "RequestTokenResponse")),
})
UNITY_GENERATED_ASSEMBLY_INFO = ASSEMBLIES["Assembly-UnityScript"] / "Properties/AssemblyInfo.cs"
UNITY_GENERATED_ASSEMBLY_INFO_CONTENTS = (
    b"using System.Diagnostics;\nusing System.Reflection;\nusing System.Runtime.CompilerServices;\n\n"
    b"[assembly: AssemblyVersion(\"0.0.0.0\")]\n"
)
DIAGNOSTIC = re.compile(r"\b(error|warning) (CS\d+):")


def trusted_references(editor_data, project, rsp):
    profile = editor_data / "UnityReferenceAssemblies/unity-4.8-api"
    engine = editor_data / "Managed/UnityEngine"
    bee = project / "Library/Bee/artifacts"
    paths = []
    for line in rsp.read_text(encoding="utf-8-sig").splitlines():
        if not line.startswith("-r:"):
            continue
        path = (project / line[3:].strip('"')).resolve()
        if (path.parent in {profile, profile / "Facades"}
                or path.parent == engine and path.name.startswith("UnityEngine")
                or path.is_relative_to(bee) and path.name == "UnityEngine.UI.ref.dll"):
            if not path.is_file():
                raise ValueError(f"missing compiler reference: {path}")
            paths.append(path)
    if len({path.name for path in paths}) != len(paths):
        raise ValueError("the Unity compiler profile contains duplicate assembly references")
    required = {"mscorlib.dll", "netstandard.dll", "UnityEngine.dll", "UnityEngine.CoreModule.dll", "UnityEngine.UI.ref.dll"}
    if missing := required - {path.name for path in paths}:
        raise ValueError(f"incomplete Unity compiler profile: {', '.join(sorted(missing))}")
    return paths


def source_inventory(export):
    assets = export / "Assets"
    if not assets.is_dir() or assets.is_symlink() or any(p.is_symlink() for p in assets.rglob("*")):
        raise ValueError("the verified Assets must exist without symlinks")
    sources = {assembly: sorted((export / folder).rglob("*.cs")) for assembly, folder in ASSEMBLIES.items()}
    if not all(sources.values()) or set(assets.rglob("*.cs")) != {p for group in sources.values() for p in group}:
        raise ValueError("recovered code does not match the three known assembly groups")
    return sources


def exclude_windows_bridge(export, sources):
    bridge = export / WINDOWS_BRIDGE
    meta = bridge.with_suffix(".cs.meta")
    if bridge not in sources[FIRSTPASS] or not meta.is_file():
        raise ValueError(f"missing Windows bridge or metadata: {bridge}")
    guid = re.findall(rb"^guid: ([0-9a-f]{32})$", meta.read_bytes(), re.MULTILINE)
    if len(guid) != 1:
        raise ValueError(f"expected exactly one script GUID in {meta}")
    markers = (*guid, b"UniShareWindowsWebview", WINDOWS_PLUGIN.encode("ascii"))
    for path in (export / "Assets").rglob("*"):
        if path != bridge and path.suffix in {".cs", ".unity", ".prefab", ".asset", ".txt"} and path.is_file():
            contents = path.read_bytes()
            if any(marker in contents for marker in markers):
                raise ValueError(f"Windows bridge or plugin is referenced by {path.relative_to(export)}")
    return {name: [path for path in files if path != bridge] for name, files in sources.items()}


def migration_sources(export, sources):
    sources = exclude_windows_bridge(export, sources)
    excluded = {export / relative for relative in SOCIAL_SOURCES}
    missing = excluded.difference(*sources.values())
    if missing:
        raise ValueError(f"unexpected social SDK inventory, missing {min(missing).relative_to(export)}")
    return {name: [path for path in files if path not in excluded] for name, files in sources.items()}


def compile_sources(compiler, assembly, sources, references, out):
    target = out / (assembly + ".dll")
    command = [*compiler, "-noconfig", "-nostdlib+", "-nologo", "-target:library", "-langversion:9.0",
               "-deterministic+", f"-out:{target}", *(f"-reference:{path}" for path in references),
               *map(str, sources)]
    run = subprocess.run(command, capture_output=True, text=True, timeout=180, cwd=out)
    log = run.stdout + run.stderr
    (out / (assembly + ".log")).write_text(log, encoding="utf-8")
    diagnostics = {kind: Counter() for kind in ("error", "warning")}
    for kind, code in DIAGNOSTIC.findall(log):
        diagnostics[kind][code] += 1
    if run.returncode == 0 and not target.is_file():
        raise RuntimeError(f"compiler did not produce the expected assembly: {assembly}")
    return {"sources": len(sources), "exit_code": run.returncode, "errors": dict(sorted(diagnostics["error"].items())),
            "warnings": dict(sorted(diagnostics["warning"].items())), "output_created": target.is_file()}


def build_syntax_tool(compiler, data, out):
    roslyn = data / "DotNetSdkRoslyn"
    runtime_config = roslyn / "csc.runtimeconfig.json"
    version = json.loads(runtime_config.read_text(encoding="utf-8"))["runtimeOptions"]["framework"]["version"]
    framework = data / "NetCoreRuntime/shared/Microsoft.NETCore.App" / version
    tool = out / "syntax-tool"
    tool.mkdir()
    libraries = [roslyn / name for name in ("Microsoft.CodeAnalysis.dll", "Microsoft.CodeAnalysis.CSharp.dll")]
    target = tool / "LegacySyntax.dll"
    local_source = Path(__file__).with_name("LegacySyntax.cs").resolve()
    command = [*compiler, "-noconfig", "-nostdlib+", "-nologo", "-target:exe", "-langversion:9.0",
               "-nullable:enable", f"-out:{target}", *(f"-r:{path}" for path in [*framework.glob("*.dll"), *libraries]),
               str(local_source)]
    subprocess.run(command, cwd=tool, check=True, timeout=60)
    for path in libraries:
        (tool / path.name).symlink_to(path)
    return [compiler[0], "exec", "--runtimeconfig", str(runtime_config), str(target)]


def apply_legacy_syntax(syntax_tool, stage, export, references, out):
    overlay = out / "source-overlay"
    refs = out / "syntax-tool" / f"{stage}-references.txt"
    refs.write_text("\n".join(map(str, references)) + "\n", encoding="utf-8")
    run = subprocess.run([*syntax_tool, str(export), str(overlay), str(refs), stage],
                         cwd=refs.parent, capture_output=True, text=True, timeout=60)
    log = out / "syntax-edits.log"
    with log.open("a", encoding="utf-8") as file:
        file.write(run.stdout + run.stderr)
    if run.returncode != 0:
        raise RuntimeError(f"{stage} syntax migration exited {run.returncode}; see {log}")


def probe(editor, project, export, managed, out, repair_syntax=False, without_windows_bridge=False):
    editor, project, export, managed = (path.resolve(strict=True) for path in (editor, project, export, managed))
    out = out.resolve()
    if any(out.is_relative_to(path) for path in (project, export, managed)):
        raise ValueError("diagnostics and assemblies must remain outside Unity projects and original data")
    version = (project / "ProjectSettings/ProjectVersion.txt").read_text(encoding="utf-8").splitlines()[0]
    packages = json.loads((project / "Packages/packages-lock.json").read_text(encoding="utf-8"))["dependencies"]
    if version != f"m_EditorVersion: {VERSION}" or packages["com.unity.ugui"]["version"] != "2.0.0":
        raise ValueError("expected the verified Unity 6 probe and uGUI 2.0.0")
    if editor.name != "Unity" or editor.parent.parent.name != VERSION:
        raise ValueError("the compiler must come from the pinned Unity Editor")
    data = editor.parent / "Data"
    rsp, = (project / "Library/Bee/artifacts").glob("*/Assembly-CSharp-Editor.rsp")
    framework = trusted_references(data, project, rsp)
    sources = source_inventory(export)
    plugin_names = list(PLUGINS)
    if repair_syntax:
        sources = migration_sources(export, sources)
    elif without_windows_bridge:
        sources = exclude_windows_bridge(export, sources)
    if not repair_syntax:
        plugin_names.append(SOCIAL_PLUGIN)
        if not without_windows_bridge:
            plugin_names.append(WINDOWS_PLUGIN)
    plugins = [managed / (name + ".dll") for name in plugin_names]
    if missing := [path for path in [*plugins, managed / (FIRSTPASS + ".dll")] if not path.is_file()]:
        raise ValueError(f"original managed compile reference is missing: {missing[0]}")

    compiler = [str(data / "NetCoreRuntime/dotnet"), str(data / "DotNetSdkRoslyn/csc.dll")]
    out.mkdir(mode=0o700)
    overlay = out / "source-overlay"
    main_repaired = False
    syntax_tool = build_syntax_tool(compiler, data, out) if repair_syntax else None
    if syntax_tool is not None:
        inventory = sorted(path.relative_to(export).as_posix() for files in sources.values() for path in files)
        (out / "syntax-tool/source-inventory.txt").write_text("\n".join(inventory) + "\n", encoding="utf-8")
        apply_legacy_syntax(syntax_tool, "dependencies", export, [*framework, *plugins], out)
    results = {}
    for assembly, files in sources.items():
        refs = list(framework)
        if assembly != "Assembly-UnityScript":
            refs.extend(plugins)
        if assembly == "Assembly-CSharp":
            use_original = results[FIRSTPASS]["exit_code"] != 0
            refs.append((managed if use_original else out) / (FIRSTPASS + ".dll"))
            if syntax_tool is not None and not use_original:
                apply_legacy_syntax(syntax_tool, "main", export, refs, out)
                main_repaired = True
        if repair_syntax:
            files = [candidate if (candidate := overlay / path.relative_to(export)).is_file() else path for path in files]
        results[assembly] = compile_sources(compiler, assembly, files, refs, out)
        if assembly == "Assembly-CSharp":
            results[assembly]["firstpass_reference"] = "original diagnostic only" if use_original else "compiled"
    report = {"unity_version": VERSION, "framework_references": len(framework),
              "original_plugin_references": plugin_names, "syntax_overlay_applied": repair_syntax,
              "excluded_windows_bridge": str(WINDOWS_BRIDGE) if repair_syntax or without_windows_bridge else None,
              "excluded_social_sources": sorted(map(str, SOCIAL_SOURCES)) if repair_syntax else [],
              "main_syntax_overlay_applied": main_repaired, "assemblies": results,
              "status": "PASS" if all(row["exit_code"] == 0 for row in results.values()) else "NOT_PASSED"}
    (out / "compile-probe.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for assembly, row in results.items():
        print(f"{assembly}: {row['sources']} source files, exit {row['exit_code']}, "
              f"{sum(row['errors'].values())} errors, {sum(row['warnings'].values())} warnings")
    return int(report["status"] != "PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("editor", "project", "export", "managed", "out"):
        parser.add_argument("--" + arg, required=True, type=Path)
    parser.add_argument("--repair-syntax", action="store_true",
                        help="migrate to a private overlay without Facebook, Twitter or the Windows bridge")
    parser.add_argument("--without-windows-bridge", action="store_true",
                        help="omit the Windows-only WebView bridge and its 32-bit socket reference")
    args = parser.parse_args()
    raise SystemExit(probe(args.editor, args.project, args.export, args.managed, args.out,
                           args.repair_syntax, args.without_windows_bridge))
