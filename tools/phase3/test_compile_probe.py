import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from compile_probe import (
    ASSEMBLIES, FIRSTPASS, PLUGINS, SOCIAL_SOURCES, VERSION, WINDOWS_BRIDGE, exclude_windows_bridge,
    probe, source_inventory, trusted_references,
)


class CompileProbeTests(unittest.TestCase):
    def test_only_uses_runtime_framework_and_the_compiled_ugui_reference(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            data, project = root / "Data", root / "probe"
            profile = data / "UnityReferenceAssemblies/unity-4.8-api"
            engine = data / "Managed/UnityEngine"
            packages = project / "Library/Bee/artifacts/probe"
            refs = [profile / "mscorlib.dll", profile / "Facades/netstandard.dll", engine / "UnityEngine.dll",
                    engine / "UnityEngine.CoreModule.dll", packages / "UnityEngine.UI.ref.dll"]
            untrusted = [engine / "UnityEditor.CoreModule.dll", packages / "Other.ref.dll",
                         project / "Assets/Plugins/UnityEngine.Addon.dll"]
            for path in refs + untrusted:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            rsp = packages / "Assembly-CSharp-Editor.rsp"
            rsp.write_text("\n".join(f'-r:"{p}"' for p in refs + untrusted)
                           + '\n-analyzer:"analyzer.dll"\n', encoding="utf-8")
            self.assertEqual(trusted_references(data, project, rsp), refs)
            refs[1].unlink()
            with self.assertRaisesRegex(ValueError, "missing compiler reference"):
                trusted_references(data, project, rsp)

    def test_refuses_a_source_outside_its_predefined_assembly_groups(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            for folder in ASSEMBLIES.values():
                path = root / folder / "Example.cs"
                path.parent.mkdir(parents=True)
                path.touch()
            self.assertEqual(len(source_inventory(root)), 3)
            (root / "Assets/Unknown.cs").touch()
            with self.assertRaisesRegex(ValueError, "three known assembly groups"):
                source_inventory(root)

    def test_windows_bridge_can_only_be_omitted_when_unreferenced(self):
        with TemporaryDirectory() as work:
            export = Path(work)
            bridge = export / WINDOWS_BRIDGE
            bridge.parent.mkdir(parents=True)
            bridge.write_text("class UniShareWindowsWebview {}", encoding="utf-8")
            guid = "0123456789abcdef0123456789abcdef"
            bridge.with_suffix(".cs.meta").write_text(f"guid: {guid}\n", encoding="utf-8")
            keep = bridge.with_name("Keep.cs")
            sources = {FIRSTPASS: [bridge, keep]}
            self.assertEqual(exclude_windows_bridge(export, sources), {FIRSTPASS: [keep]})
            self.assertTrue(bridge.is_file())
            scene = export / "Assets/Example.unity"
            scene.write_text(f"m_Script: {{guid: {guid}}}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Example.unity"):
                exclude_windows_bridge(export, sources)

    def test_main_migration_requires_new_firstpass_not_diagnostic_fallback(self):
        main = "Assembly-CSharp"
        for firstpass_fails in (False, True):
            with self.subTest(firstpass_fails=firstpass_fails), TemporaryDirectory() as work:
                root = Path(work)
                project, export, managed, out = (root / name for name in ("probe", "export", "managed", "results"))
                editor = root / VERSION / "Editor/Unity"
                fixtures = {
                    editor: "",
                    project / "ProjectSettings/ProjectVersion.txt": f"m_EditorVersion: {VERSION}\n",
                    project / "Packages/packages-lock.json": '{"dependencies":{"com.unity.ugui":{"version":"2.0.0"}}}',
                    project / "Library/Bee/artifacts/test/Assembly-CSharp-Editor.rsp": "",
                    **{managed / f"{name}.dll": "" for name in (*PLUGINS, FIRSTPASS)},
                    **{export / folder / "Example.cs": "class Original {}" for folder in ASSEMBLIES.values()},
                    **{export / path: "" for path in SOCIAL_SOURCES},
                    export / WINDOWS_BRIDGE: "",
                    export / WINDOWS_BRIDGE.with_suffix(".cs.meta"): "guid: 0123456789abcdef0123456789abcdef\n",
                }
                for path, content in fixtures.items():
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(content, encoding="utf-8")
                rebuilt = out / f"{FIRSTPASS}.dll"
                legacy = managed / rebuilt.name
                relative_main = ASSEMBLIES[main] / "Example.cs"
                overlaid_main = out / "source-overlay" / relative_main

                def build_tool(_compiler, _data, out):
                    (out / "syntax-tool").mkdir()
                    return ["test"]

                def migrate(_tool, stage, _export, refs, _out):
                    paths = (out / "syntax-tool/source-inventory.txt").read_text().splitlines()
                    self.assertEqual(set(paths), {(folder / "Example.cs").as_posix() for folder in ASSEMBLIES.values()})
                    if stage == "main":
                        self.assertTrue(rebuilt.is_file())
                        self.assertIn(rebuilt, refs)
                        self.assertNotIn(legacy, refs)
                        overlaid_main.parent.mkdir(parents=True)
                        overlaid_main.write_text("class Migrated {}", encoding="utf-8")

                def compile_assembly(_compiler, assembly, files, refs, _out):
                    self.assertEqual(len(files), 1)
                    self.assertTrue({"IFacebook.dll", "UnishareSocketLib.dll"}.isdisjoint(path.name for path in refs))
                    if assembly == FIRSTPASS and not firstpass_fails:
                        rebuilt.touch()
                    if assembly == main:
                        self.assertEqual(refs[-1], legacy if firstpass_fails else rebuilt)
                        self.assertEqual(files, [export / relative_main if firstpass_fails else overlaid_main])
                    return {"sources": len(files), "errors": {}, "warnings": {},
                            "exit_code": int(assembly == FIRSTPASS and firstpass_fails)}

                with patch("compile_probe.trusted_references", return_value=[]), \
                        patch("compile_probe.build_syntax_tool", side_effect=build_tool), \
                        patch("compile_probe.apply_legacy_syntax", side_effect=migrate) as migration, \
                        patch("compile_probe.compile_sources", side_effect=compile_assembly), \
                        patch("compile_probe.print", create=True):
                    self.assertEqual(probe(editor, project, export, managed, out, repair_syntax=True), int(firstpass_fails))

                self.assertEqual([call.args[1] for call in migration.call_args_list],
                                 ["dependencies"] if firstpass_fails else ["dependencies", "main"])
                report = json.loads((out / "compile-probe.json").read_text(encoding="utf-8"))
                self.assertEqual(report["main_syntax_overlay_applied"], not firstpass_fails)
