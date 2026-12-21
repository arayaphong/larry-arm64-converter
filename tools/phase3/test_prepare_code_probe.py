import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from compile_probe import (
    ASSEMBLIES, PLUGINS, VERSION, WINDOWS_BRIDGE, WINDOWS_PLUGIN,
    UNITY_GENERATED_ASSEMBLY_INFO, UNITY_GENERATED_ASSEMBLY_INFO_CONTENTS,
)
from prepare_code_probe import prepare


class PrepareCodeProbeTests(unittest.TestCase):
    def make_inputs(self, root):
        project, export, overlay, out = (root / name for name in ("project", "export", "overlay", "new"))
        for name in ("ProjectSettings", "Packages", "Assets/Editor"):
            (project / name).mkdir(parents=True, exist_ok=True)
        overlay.mkdir()
        (project / "ProjectSettings/ProjectVersion.txt").write_text(f"m_EditorVersion: {VERSION}\n")
        (project / "ProjectSettings/EditorBuildSettings.asset").write_text("  m_Scenes: []\n")
        (project / "Packages/manifest.json").write_text("{}\n")
        (project / "Assets/Editor/AssetProbe.cs").write_text("class AssetProbe {}\n")
        (project / "Assets/Editor/AssetProbe.cs.meta").write_text("guid: audit-tool\n")

        for folder in ASSEMBLIES.values():
            source = export / folder / "Example.cs"
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_text("class Example {}\n")
            source.with_name(source.name + ".meta").write_text("guid: source\n")
        (export / ASSEMBLIES["Assembly-UnityScript"] / "Example.cs.meta").unlink()
        assembly_info = export / UNITY_GENERATED_ASSEMBLY_INFO
        assembly_info.parent.mkdir(parents=True, exist_ok=True)
        assembly_info.write_bytes(UNITY_GENERATED_ASSEMBLY_INFO_CONTENTS)
        bridge = export / WINDOWS_BRIDGE
        bridge.parent.mkdir(parents=True, exist_ok=True)
        bridge.write_text("class UniShareWindowsWebview {}\n")
        bridge.with_name(bridge.name + ".meta").write_text("guid: 0123456789abcdef0123456789abcdef\n")
        for name in (*PLUGINS, WINDOWS_PLUGIN):
            plugin = export / "Assets/Plugins" / (name + ".dll")
            plugin.parent.mkdir(parents=True, exist_ok=True)
            plugin.write_bytes(b"MZ" + name.encode("ascii"))
            plugin.with_name(plugin.name + ".meta").write_text(f"guid: {name}\n")
        (export / "Assets/Example.unity").write_text("--- !u!1 &1\n")
        return project, export, overlay, out

    def test_isolated_copy_preserves_metas_and_omits_only_windows_bridge_plugin(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            project, export, overlay, out = self.make_inputs(root)
            migrated = overlay / (str(ASSEMBLIES["Assembly-CSharp-firstpass"]) + "/Example.cs")
            migrated.parent.mkdir(parents=True)
            migrated.write_text("class Example { int migrated; }\n")
            plan = prepare(project, export, overlay, out)
            self.assertEqual(plan["sourceFileCount"], 3)
            self.assertEqual(plan["buildSceneCount"], 0)
            self.assertIn(UNITY_GENERATED_ASSEMBLY_INFO.as_posix(), plan["excludedSources"])
            self.assertFalse((out / UNITY_GENERATED_ASSEMBLY_INFO).exists())
            self.assertEqual((out / (str(ASSEMBLIES["Assembly-CSharp-firstpass"]) + "/Example.cs")).read_text(),
                             migrated.read_text())
            self.assertEqual((out / (str(ASSEMBLIES["Assembly-CSharp-firstpass"]) + "/Example.cs.meta")).read_bytes(),
                             (export / (str(ASSEMBLIES["Assembly-CSharp-firstpass"]) + "/Example.cs.meta")).read_bytes())
            self.assertFalse((out / (str(ASSEMBLIES["Assembly-UnityScript"]) + "/Example.cs.meta")).exists())
            self.assertFalse((out / WINDOWS_BRIDGE).exists())
            self.assertFalse((out / "Assets/Plugins" / (WINDOWS_PLUGIN + ".dll")).exists())
            self.assertEqual(len(plan["plugins"]), len(PLUGINS) - 1)
            self.assertTrue((out / "code-import-plan.json").is_file())
            self.assertEqual((out / "Assets/Editor/AssetProbe.cs").read_bytes(),
                             (Path(__file__).with_name("AssetProbe.cs")).read_bytes())
            self.assertEqual((out / "Assets/Editor/AssetProbe.cs.meta").read_text(),
                             "guid: audit-tool\n")
            with self.assertRaises(FileExistsError):
                prepare(project, export, overlay, out)

    def test_refuses_a_build_scene(self):
        with TemporaryDirectory() as work:
            project, export, overlay, out = self.make_inputs(Path(work))
            (project / "ProjectSettings/EditorBuildSettings.asset").write_text(
                "m_Scenes:\n- enabled: 1\n  path: Assets/Game.unity\n"
            )
            with self.assertRaisesRegex(ValueError, "no build scenes"):
                prepare(project, export, overlay, out)

    def test_refuses_a_serialized_bridge_reference(self):
        with TemporaryDirectory() as work:
            project, export, overlay, out = self.make_inputs(Path(work))
            (export / "Assets/Example.unity").write_text(
                "m_Script: {fileID: 11500000, guid: 0123456789abcdef0123456789abcdef, type: 3}\n"
            )
            with self.assertRaisesRegex(ValueError, "Example.unity"):
                prepare(project, export, overlay, out)


if __name__ == "__main__":
    unittest.main()
