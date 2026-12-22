import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zipfile
from unittest.mock import patch

from compile_probe import (
    ASSEMBLIES, PLUGINS, SOCIAL_PLUGIN, SOCIAL_SOURCES, VERSION, WINDOWS_BRIDGE, WINDOWS_PLUGIN,
    UNITY_GENERATED_ASSEMBLY_INFO, UNITY_GENERATED_ASSEMBLY_INFO_CONTENTS,
)
from player_assets import read_icon
from prepare_code_probe import (
    check_removed_services, defer_thug_agent, exclude_storefront, prepare, resolve_mesh_names,
    restore_scene_materials,
)


ALLEY = Path("Assets/Scenes/Room170MuggersAlley.unity")
THUG_META = ASSEMBLIES["Assembly-CSharp"] / "NPCThug.cs.meta"
THUG_GUID = "a" * 32
ALLEY_YAML = f"""--- !u!1 &9
GameObject:
  m_Name: ThugNavAgent
  m_IsActive: 1
  m_Component:
  - 195: {{fileID: 310}}
--- !u!1 &20
GameObject:
  m_Name: ThugSpawnPoint
--- !u!195 &310
NavMeshAgent:
  m_GameObject: {{fileID: 9}}
  m_Enabled: 1
--- !u!114 &392
MonoBehaviour:
  m_Enabled: 1
  m_Script: {{fileID: 11500000, guid: {THUG_GUID}, type: 3}}
  m_ThugScript: {{fileID: 9}}
  m_NavAgent: {{fileID: 310}}
  m_SpawnPoint: {{fileID: 20}}
""".replace("\n", "\r\n").encode()


class PrepareCodeProbeTests(unittest.TestCase):
    def make_inputs(self, root):
        project, export, overlay, out = (root / name for name in ("project", "export", "overlay", "new"))
        for name in ("ProjectSettings", "Packages", "Assets/Editor"):
            (project / name).mkdir(parents=True, exist_ok=True)
        overlay.mkdir()
        (project / "ProjectSettings/ProjectVersion.txt").write_text(f"m_EditorVersion: {VERSION}\n")
        (project / "ProjectSettings/EditorBuildSettings.asset").write_text("  m_Scenes: []\n")
        (project / "ProjectSettings/TagManager.asset").write_text("  tags: []\n  layers:\n  - Default\n")
        (export / "ProjectSettings").mkdir(parents=True)
        (export / "ProjectSettings/TagManager.asset").write_text("  tags:\n  - MenuObject\n  - UIManager\n  - PlayerWalkArea\n  - WalkTransition\n  - Larry\n  - Backdrop\n  - Other\n")
        assets = project / "Assets"
        storefront = assets / "Resources/storefrontprefabs"
        storefront.mkdir(parents=True)
        storefront.with_suffix(".meta").write_text(f"guid: {500:032x}\n")
        for index, (name, count) in enumerate([
            ("cart_item", 19), ("product", 10), ("product_landscape", 10),
            ("product_portrait", 10), ("storefrontui", 256), ("summary_item", 6),
        ], start=501):
            (storefront / f"{name}.prefab").write_text("".join(
                f"--- !u!114 &{i}\nMonoBehaviour:\n  m_Script: {{fileID: 0}}\n"
                for i in range(1, count + 1)
            ))
            (storefront / f"{name}.prefab.meta").write_text(f"guid: {index:032x}\n")
        (assets / "Resources/IAPManager.prefab").write_text("keep")
        for folder in ("Material", "Texture2D", "Shader"):
            (assets / folder).mkdir()
        for index, shader in enumerate(("Unlit-Normal", "Particle Alpha Blend", "Particle Add",
                                        "Mobile-Particle-Alpha", "Alpha-Diffuse")):
            (assets / "Shader" / f"{shader}.shader.meta").write_text(f"guid: {index+40:032x}\n")
        layers = ("MainMenuBackground", "MainMenuAlpha", "MainMenuAlpha2", "MainMenuAlpha3", "MainMenuLogo",
                  "CreditsBackground", "CreditsAlpha", "CreditsAlpha2", "CreditsWindowBlink",
                  "BarExteriorBackground", "BarExteriorAlpha", "BarExteriorAdditive", "FX_BlowingPaper",
                  "BarInteriorBackground", "BarInteriorAlpha", "BarInteriorAdditive", "LarrySitStool1Mat",
                  "LarryIdleA1Mat", "LarryIdleB1Mat", "LarryIdleC1Mat", "LarryIdleD1Mat",
                  "LarryWalkBack1Mat", "LarryWalkSideB1Mat", "LarryReactToPee1Mat")
        for index, layer in enumerate(layers):
            tex = "larry-logo_Credits-3" if layer == "MainMenuLogo" else layer
            mat = "MainMenuLogoMat" if layer == "MainMenuLogo" else layer + "_mat"
            if layer.startswith(("BarExterior", "BarInterior", "FX_", "Larry")):
                mat = layer
            shader = 40 if layer.endswith("Background") else 41
            if layer.endswith("Additive"):
                shader = 42
            elif layer == "FX_BlowingPaper":
                shader = 43
            elif layer.startswith("Larry"):
                shader = 44
            has_alpha = layer in ("MainMenuAlpha2", "MainMenuAlpha3", "CreditsAlpha", "CreditsAlpha2", "CreditsWindowBlink")
            (assets / "Texture2D" / f"{tex}.png.meta").write_text(
                f"guid: {50+index:032x}\n  alphaUsage: {int(has_alpha)}\n")
            (assets / "Material" / f"{mat}.mat").write_text(
                f"  m_Shader: {{fileID: 4800000, guid: {shader:032x}, type: 3}}\n"
                f"  m_Texture: {{fileID: 2800000, guid: {50+index:032x}, type: 3}}\n")
        for index, size in enumerate(("Small", "Large")):
            texture = assets / "Texture2D" / f"form-desk-paper-{size.lower()}.png.meta"
            texture.write_text(f"guid: {9000+index:032x}\n  alphaUsage: 0\n")
            (assets / "Material" / f"AgeVerificationBG{size}Mat.mat").write_text(
                f"  m_Shader: {{fileID: 4800000, guid: {40:032x}, type: 3}}\n"
                f"  m_Texture: {{fileID: 2800000, guid: {9000+index:032x}, type: 3}}\n")
        (project / "Packages/manifest.json").write_text("{}\n")
        (project / "Assets/Editor/AssetProbe.cs").write_text("class AssetProbe {}\n")
        (project / "Assets/Editor/AssetProbe.cs.meta").write_text("guid: audit-tool\n")

        (project / ALLEY).parent.mkdir()
        (project / ALLEY).write_bytes(ALLEY_YAML)
        for group, folder in ASSEMBLIES.items():
            source = export / folder / ("NPCThug.cs" if group == "Assembly-CSharp" else "Example.cs")
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_text("class Example {}\n")
            source.with_name(source.name + ".meta").write_text("guid: source\n")
        (export / THUG_META).write_text(f"guid: {THUG_GUID}\n")
        (export / ASSEMBLIES["Assembly-UnityScript"] / "Example.cs.meta").unlink()
        assembly_info = export / UNITY_GENERATED_ASSEMBLY_INFO
        assembly_info.parent.mkdir(parents=True, exist_ok=True)
        assembly_info.write_bytes(UNITY_GENERATED_ASSEMBLY_INFO_CONTENTS)
        bridge = export / WINDOWS_BRIDGE
        bridge.parent.mkdir(parents=True, exist_ok=True)
        bridge.write_text("class UniShareWindowsWebview {}\n")
        bridge.with_name(bridge.name + ".meta").write_text("guid: 0123456789abcdef0123456789abcdef\n")
        for index, path in enumerate(sorted(SOCIAL_SOURCES), start=100):
            (export / path).parent.mkdir(parents=True, exist_ok=True)
            (export / path).write_text("class Removed {}\n")
            (export / path).with_suffix(".cs.meta").write_text(f"guid: {index:032x}\n")
        for index, name in enumerate((*PLUGINS, WINDOWS_PLUGIN, SOCIAL_PLUGIN)):
            plugin = export / "Assets/Plugins" / (name + ".dll")
            plugin.parent.mkdir(parents=True, exist_ok=True)
            plugin.write_bytes(b"MZ" + name.encode("ascii"))
            plugin.with_name(plugin.name + ".meta").write_text(f"guid: {index:032x}\n")
        (export / "Assets/Example.unity").write_text("--- !u!1 &1\n")
        return project, export, overlay, out

    @patch("prepare_code_probe.repair_shaders", return_value={})
    @patch("prepare_code_probe.clean_assets", return_value=set())
    @patch("prepare_code_probe.clean_scenes", return_value=set())
    def test_isolated_copy_preserves_metas_and_excludes_services(self, scenes, assets, shaders):
        with TemporaryDirectory() as work:
            root = Path(work)
            project, export, overlay, out = self.make_inputs(root)
            migrated = overlay / (str(ASSEMBLIES["Assembly-CSharp-firstpass"]) + "/Example.cs")
            migrated.parent.mkdir(parents=True)
            migrated.write_text("class Example { int migrated; }\n")
            xapk = root / "game.xapk"
            with zipfile.ZipFile(xapk, "w") as archive:
                archive.writestr("icon.png", b"test icon")
            with patch("player_assets.ICON_SHA256", hashlib.sha256(b"test icon").hexdigest()):
                plan = prepare(project, export, overlay, out, xapk=xapk)
                self.assertEqual(read_icon(out / "Assets"), b"test icon")
            self.assertFalse((project / "Assets/LauncherIcon.png").exists())
            storefront = Path("Assets/Resources/storefrontprefabs")
            self.assertTrue((project / storefront / "storefrontui.prefab").is_file())
            self.assertFalse((out / storefront).exists())
            self.assertFalse((out / storefront.with_suffix(".meta")).exists())
            self.assertEqual((out / "Assets/Resources/IAPManager.prefab").read_text(), "keep")
            self.assertEqual(plan["excludedResources"], sorted(
                "storefrontprefabs/" + p.stem for p in (project / storefront).glob("*.prefab")
            ))
            self.assertEqual(plan["sourceFileCount"], 4)
            navigation = "Assets/Scripts/SceneNavigation.cs"
            self.assertIn(navigation, plan["sourceFiles"])
            self.assertEqual((out / navigation).read_bytes(),
                             Path(__file__).with_name("SceneNavigation.cs").read_bytes())
            for script in ("NavigationAudit.cs", "PlayerSplash.cs", "LauncherIcon.cs"):
                editor_file = "Assets/Editor/" + script
                self.assertNotIn(editor_file, plan["sourceFiles"])
                self.assertEqual((out / editor_file).read_bytes(), Path(__file__).with_name(script).read_bytes())
            self.assertEqual((project / ALLEY).read_bytes(), ALLEY_YAML)
            self.assertEqual((out / ALLEY).read_bytes(),
                             ALLEY_YAML.replace(b"m_Enabled: 1", b"m_Enabled: 0", 1))
            for room in ("BarExterior", "BarInterior"):
                for layer, shader_id in (("Background", 10752), ("Alpha", 203), ("Additive", 200)):
                    data = (out / f"Assets/Material/{room}{layer}.mat").read_text()
                    self.assertIn(f"fileID: {shader_id}, guid: 0000000000000000f000000000000000, type: 0", data)
            for name, shader in (("FX_BlowingPaper", 10721), ("LarryIdleA1Mat", 10750), ("LarryWalkSideB1Mat", 10750),
                                 ("LarrySitStool1Mat", 10750)):
                data = (out / f"Assets/Material/{name}.mat").read_text()
                self.assertIn(f"fileID: {shader}, guid: 0000000000000000f000000000000000, type: 0", data)
                self.assertIn("alphaUsage: 1", (out / f"Assets/Texture2D/{name}.png.meta").read_text())
            self.assertEqual((out / "ProjectSettings/TagManager.asset").read_text(),
                             "  tags:\n  - MenuObject\n  - UIManager\n  - PlayerWalkArea\n  - WalkTransition\n  - Larry\n  - Backdrop\n  layers:\n  - Default\n")
            for layer in ("MainMenuBackground", "MainMenuAlpha", "MainMenuAlpha2", "MainMenuAlpha3"):
                shader_id = 10752 if layer == "MainMenuBackground" else 203
                data = (out / "Assets/Material" / f"{layer}_mat.mat").read_text()
                self.assertIn(f"fileID: {shader_id}, guid: 0000000000000000f000000000000000, type: 0", data)
            for name in ("MainMenuAlpha", "MainMenuAlpha2", "MainMenuAlpha3", "larry-logo_Credits-3"):
                self.assertIn("alphaUsage: 1", (out / "Assets/Texture2D" / f"{name}.png.meta").read_text())
            for path in ("Assets/Texture2D/MainMenuBackground.png.meta", "Assets/Material/MainMenuLogoMat.mat"):
                self.assertEqual((project / path).read_bytes(), (out / path).read_bytes())
            self.assertIn("alphaUsage: 0", (project / "Assets/Texture2D/MainMenuAlpha.png.meta").read_text())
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
            self.assertFalse((out / "Assets/Plugins/IFacebook.dll").exists())
            self.assertEqual(len(plan["plugins"]), 4)
            self.assertEqual(len(SOCIAL_SOURCES), 34)
            for path in SOCIAL_SOURCES:
                self.assertFalse((out / path).exists())
                self.assertTrue((export / path).is_file())
                self.assertIn(path.as_posix(), plan["excludedSources"])
            assets.assert_called_once_with(root / "new.staging/Assets")
            shaders.assert_called_once_with(root / "new.staging/Assets")
            scenes.assert_called_once_with(root / "new.staging/Assets",
                                           {f"{i:032x}" for i in [5, *range(100, 134)]})
            self.assertTrue((out / "code-import-plan.json").is_file())
            self.assertEqual((out / "Assets/Editor/AssetProbe.cs").read_bytes(),
                             (Path(__file__).with_name("AssetProbe.cs")).read_bytes())
            self.assertEqual((out / "Assets/Editor/AssetProbe.cs.meta").read_text(),
                             "guid: audit-tool\n")
            with self.assertRaises(FileExistsError):
                prepare(project, export, overlay, out)

    def test_launcher_icon_rejects_missing_or_unexpected_artwork(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            xapk = root / "game.xapk"
            with zipfile.ZipFile(xapk, "w") as archive:
                archive.writestr("other/icon.png", b"unexpected")
            with self.assertRaisesRegex(ValueError, "icon.png"):
                read_icon(root, xapk)
            with zipfile.ZipFile(xapk, "w") as archive:
                archive.writestr("icon.png", b"unexpected")
            with self.assertRaisesRegex(ValueError, "unexpected launcher icon"):
                read_icon(root, xapk)

    def test_case_collisions_keep_both_meshes_and_their_guids(self):
        with TemporaryDirectory() as work:
            assets = Path(work)
            folder = assets / "Mesh"
            folder.mkdir()
            for stem in ("cloud1", "Cloud1", "Streetlamp", "StreetLamp", "cloud2"):
                for ext in (".asset", ".asset.meta"):
                    (folder / (stem + ext)).write_text(stem + ext)
            self.assertEqual(resolve_mesh_names(assets), {
                "cloud1.asset": "cloud1_legacy.asset", "Streetlamp.asset": "Streetlamp_legacy.asset",
            })
            for file in folder.iterdir():
                self.assertEqual(file.read_text(), file.name.replace("_legacy", ""))
            self.assertEqual(len({p.name.lower() for p in folder.iterdir()}), 10)
            self.assertEqual(resolve_mesh_names(assets), {})

    def test_mesh_rename_never_overwrites_an_existing_meta(self):
        with TemporaryDirectory() as work:
            folder = Path(work) / "Mesh"
            folder.mkdir()
            for name in ("cloud1", "Cloud1", "cloud2", "Cloud2"):
                (folder / f"{name}.asset").touch()
                (folder / f"{name}.asset.meta").touch()
            (folder / "cloud2_legacy.asset.meta").write_text("keep")
            with self.assertRaisesRegex(ValueError, "cloud2"):
                resolve_mesh_names(folder.parent)
            self.assertEqual((folder / "cloud2_legacy.asset.meta").read_text(), "keep")
            self.assertTrue((folder / "cloud1.asset").exists())

    def test_storefront_rejects_new_assets_or_bound_scripts_before_removal(self):
        with TemporaryDirectory() as work:
            project, *_ = self.make_inputs(Path(work))
            folder = project / "Assets/Resources/storefrontprefabs"
            extra = folder / "new.prefab"
            extra.touch()
            with self.assertRaisesRegex(ValueError, "inventory"):
                exclude_storefront(project / "Assets")
            extra.unlink()
            meta = folder / "cart_item.prefab.meta"
            original = meta.read_bytes()
            meta.write_bytes((folder / "product.prefab.meta").read_bytes())
            with self.assertRaisesRegex(ValueError, "metadata"):
                exclude_storefront(project / "Assets")
            meta.write_bytes(original)
            last = folder / "summary_item.prefab"
            last.write_bytes(last.read_bytes().replace(b"fileID: 0", b"fileID: 11500000", 1))
            with self.assertRaisesRegex(ValueError, "summary_item"):
                exclude_storefront(project / "Assets")
            self.assertEqual(len(list(folder.iterdir())), 12)

    def test_storefront_references_block_publication(self):
        with TemporaryDirectory() as work:
            project, *_ = self.make_inputs(Path(work))
            assets = project / "Assets"
            removed = exclude_storefront(assets)
            scene = assets / "Example.unity"
            scene.write_text(f"prefab: {{fileID: 1, guid: {501:032x}, type: 3}}")
            with self.assertRaisesRegex(ValueError, "Example.unity"):
                check_removed_services(assets, removed)
            scene.unlink()
            (assets / "Load.cs").write_text('Resources.Load("StoreFrontPrefabs/product");')
            with self.assertRaisesRegex(ValueError, "Load.cs"):
                check_removed_services(assets, removed)

    def test_deferred_agent_rejects_drift_without_writing(self):
        with TemporaryDirectory() as work:
            project = Path(work)
            (project / ALLEY).parent.mkdir(parents=True)
            (project / THUG_META).parent.mkdir(parents=True)
            (project / THUG_META).write_text(f"guid: {THUG_GUID}\n")
            for old, new in (
                (b"ThugNavAgent", b"OtherAgent"),
                (b"m_Enabled: 1", b"m_Enabled: 0"),
                (b"m_Enabled: 1", b"m_Enabled: 1\n  m_Enabled: 0"),
                (b"m_GameObject: {fileID: 9}", b"m_GameObject: {fileID: 20}"),
                (b"m_NavAgent: {fileID: 310}", b"m_NavAgent: {fileID: 311}"),
                (THUG_GUID.encode(), b"b" * 32),
                (b"--- !u!195 &310", b"--- !u!195 &311\nNavMeshAgent:\n--- !u!195 &310"),
            ):
                with self.subTest(change=new):
                    modified = ALLEY_YAML.replace(old, new, 1)
                    (project / ALLEY).write_bytes(modified)
                    with self.assertRaisesRegex(ValueError, "Room170"):
                        defer_thug_agent(project / "Assets")
                    self.assertEqual((project / ALLEY).read_bytes(), modified)

    def test_credits_layers_keep_textures_and_use_opaque_sky_and_transparent_foreground(self):
        with TemporaryDirectory() as work:
            project, _, _, _ = self.make_inputs(Path(work))
            assets = project / "Assets"
            materials = assets / "Material"
            # A material using the same placeholder shader outside Credits must stay intact.
            (materials / "Other.mat").write_bytes((materials / "CreditsAlpha_mat.mat").read_bytes())
            before = {p: p.read_bytes() for p in assets.rglob("*") if p.is_file()}
            restore_scene_materials(assets)
            expected = {"CreditsBackground": 10752, "CreditsAlpha": 203,
                        "CreditsAlpha2": 203, "CreditsWindowBlink": 203}
            for layer, shader_id in expected.items():
                path = materials / f"{layer}_mat.mat"
                data = path.read_bytes()
                self.assertEqual(data.splitlines()[1:], before[path].splitlines()[1:])
                self.assertIn(f"fileID: {shader_id}, guid: 0000000000000000f000000000000000, type: 0".encode(), data)
                meta = assets / "Texture2D" / f"{layer}.png.meta"
                self.assertEqual(meta.read_bytes(), before[meta])
            self.assertEqual((materials / "Other.mat").read_bytes(), before[materials / "Other.mat"])

    def test_age_forms_use_unlit_texture_without_changing_paper_or_other_materials(self):
        with TemporaryDirectory() as work:
            project, _, _, _ = self.make_inputs(Path(work))
            assets = project / "Assets"
            materials = assets / "Material"
            other = materials / "Other.mat"
            other.write_bytes((materials / "AgeVerificationBGSmallMat.mat").read_bytes())
            before = {p: p.read_bytes() for p in assets.rglob("*") if p.is_file()}
            restore_scene_materials(assets)
            for size in ("Small", "Large"):
                path = materials / f"AgeVerificationBG{size}Mat.mat"
                expected = before[path].replace(
                    f"fileID: 4800000, guid: {40:032x}, type: 3".encode(),
                    b"fileID: 10752, guid: 0000000000000000f000000000000000, type: 0")
                self.assertEqual(path.read_bytes(), expected)
                texture = assets / "Texture2D" / f"form-desk-paper-{size.lower()}.png.meta"
                self.assertEqual(texture.read_bytes(), before[texture])
            self.assertEqual(other.read_bytes(), before[other])

    def test_swapped_age_form_textures_abort_before_writing(self):
        with TemporaryDirectory() as work:
            project, _, _, _ = self.make_inputs(Path(work))
            assets = project / "Assets"
            small = assets / "Material/AgeVerificationBGSmallMat.mat"
            large = assets / "Material/AgeVerificationBGLargeMat.mat"
            large.write_bytes(small.read_bytes())
            before = small.read_bytes()
            with self.assertRaisesRegex(ValueError, "unexpected texture in AgeVerificationBGLargeMat"):
                restore_scene_materials(assets)
            self.assertEqual(small.read_bytes(), before)

    def test_unknown_window_shader_does_not_partially_patch_layers(self):
        with TemporaryDirectory() as work:
            project, _, _, _ = self.make_inputs(Path(work))
            assets = project / "Assets"
            windows = assets / "Material/CreditsWindowBlink_mat.mat"
            windows.write_bytes(windows.read_bytes().replace(b"4800000", b"1234567"))
            before = {p: p.read_bytes() for p in assets.rglob("*") if p.is_file()}
            with self.assertRaisesRegex(ValueError, "unexpected shader in CreditsWindowBlink"):
                restore_scene_materials(assets)
            for path, data in before.items():
                self.assertEqual(path.read_bytes(), data)

    def test_interior_does_not_accept_exterior_atlas(self):
        with TemporaryDirectory() as work:
            project, export, overlay, out = self.make_inputs(Path(work))
            materials = project / "Assets/Material"
            (materials / "BarInteriorAlpha.mat").write_bytes((materials / "BarExteriorAlpha.mat").read_bytes())
            with self.assertRaisesRegex(ValueError, "unexpected texture in BarInteriorAlpha"):
                prepare(project, export, overlay, out)
            self.assertFalse(out.exists())
            self.assertFalse(out.with_suffix(".staging").exists())

    def test_unexpected_menu_material_cancels_staging(self):
        with TemporaryDirectory() as work:
            project, export, overlay, out = self.make_inputs(Path(work))
            (project / "Assets/Material/MainMenuAlpha3_mat.mat").write_text("unrelated material")
            with self.assertRaisesRegex(ValueError, "unexpected texture"):
                prepare(project, export, overlay, out)
            self.assertFalse(out.exists())
            self.assertFalse(out.with_suffix(".staging").exists())

    def test_stale_overlay_cannot_reintroduce_social_code(self):
        with TemporaryDirectory() as work:
            project, export, overlay, out = self.make_inputs(Path(work))
            old = overlay / ASSEMBLIES["Assembly-CSharp"] / "FB.cs"
            old.parent.mkdir(parents=True)
            old.touch()
            with self.assertRaisesRegex(ValueError, "unexpected source"):
                prepare(project, export, overlay, out)
            self.assertFalse(out.exists())

    def test_missing_removed_metadata_aborts_staging_without_touching_source(self):
        with TemporaryDirectory() as work:
            project, export, overlay, out = self.make_inputs(Path(work))
            (export / "Assets/Plugins/IFacebook.dll.meta").unlink()
            with self.assertRaisesRegex(ValueError, "missing metadata"):
                prepare(project, export, overlay, out)
            self.assertFalse(out.exists())
            self.assertFalse(out.with_suffix(".staging").exists())
            self.assertTrue((export / "Assets/Plugins/IFacebook.dll").is_file())

    def test_rejects_surviving_provider_calls_and_removed_guid(self):
        with TemporaryDirectory() as work:
            assets = Path(work)
            guid = "c" * 32
            for name, text in (("Menu.cs", "FB.Init();"), ("Auth.cs", "newTwitter.I.Init();"),
                               ("Extra.asset", "m_Icon: {fileID: 1, guid: " + guid + ", type: 3}")):
                with self.subTest(name=name):
                    path = assets / name
                    path.write_text(text)
                    with self.assertRaisesRegex(ValueError, name):
                        check_removed_services(assets, {guid})
                    path.unlink()
            (assets / "Legacy.dll").write_bytes("https://api.twitter.com".encode("utf-16le"))
            with self.assertRaisesRegex(ValueError, "Legacy.dll"):
                check_removed_services(assets, {guid})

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
