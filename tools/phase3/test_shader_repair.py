import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from shader_repair import BUILTIN, SCROLL, TINTED, effect_source, modernize_glass, repair_shaders


class ShaderRepairTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.assets = Path(tmp.name)

    def shader(self, name, index=1, dummy=True):
        path = self.assets / f"{index}.shader"
        key = f"{index:032x}"
        body = "//DummyShaderTextExporter\n#pragma surface surf Lambert" if dummy else "SubShader {}"
        path.write_text(f'Shader "{name}" {{\nProperties {{}}\n{body}\n}}')
        path.with_suffix(".shader.meta").write_text(f"guid: {key}\n")
        return key

    def material(self, name, key, extra=""):
        path = self.assets / f"{name}.mat"
        path.write_text(f"  m_Shader: {{fileID: 4800000, guid: {key}, type: 3}}\n" + extra)
        return path

    def test_opaque_and_transparent_are_distinct_and_keep_uv(self):
        opaque = self.material("Room", self.shader("Unlit/Texture"), "m_Offset: {x: 1, y: 0}\n")
        overlay = self.material("Stars", self.shader("Particles/Alpha Blended", 2))
        fade = self.material("SplashFadeMat", self.shader("Transparent/Diffuse", 3))
        sprite = self.material("LarryPose", f"{3:032x}", "second: {r: 0.5019608, g: 0.5019608, b: 0.5019608, a: 1}")
        report = repair_shaders(self.assets)
        self.assertEqual(report["changedMaterials"], 4)
        for path, target in ((opaque, 10752), (overlay, 203), (fade, 30), (sprite, 10750)):
            self.assertIn(f"fileID: {target}, guid: {BUILTIN}, type: 0", path.read_text())
        self.assertTrue(opaque.read_text().endswith("m_Offset: {x: 1, y: 0}\n"))
        self.assertEqual(list(self.assets.glob("*.shader*")), [])

    def test_additive_lookup_and_material_agree(self):
        path = self.assets / "Scripts/Assembly-CSharp/MaterialTintAnim.cs"
        path.parent.mkdir(parents=True)
        path.write_text('Shader.Find("Particles/Additive")')
        mat = self.material("Glow", self.shader("Particles/Additive"))
        repair_shaders(self.assets)
        self.assertIn("fileID: 200,", mat.read_text())
        self.assertEqual(path.read_text(), 'Shader.Find("Legacy Shaders/Particles/Additive")')

    def test_only_enable_alpha_where_used_and_present(self):
        key = self.shader("Sprite/Vertex Colored, Fast", dummy=False)
        bg = self.shader("Unlit/Texture", 2)
        for i, alpha in enumerate((80, 255, 40)):
            tex = self.assets / f"{i}.png"
            Image.new("RGBA", (1, 1), (1, 2, 3, alpha)).save(tex)
            tex.with_suffix(".png.meta").write_text(f"guid: {i+10:032x}\n  alphaUsage: 0\n")
            self.material(str(i), key if i < 2 else bg,
                          f"m_Texture: {{fileID: 2800000, guid: {i+10:032x}, type: 3}}")
        self.assertEqual(repair_shaders(self.assets)["enabledAlpha"], ["0.png.meta"])
        self.assertTrue((self.assets / "1.shader").exists())
        self.assertEqual(repair_shaders(self.assets)["enabledAlpha"], [])

    def test_external_reference_blocks_removal_before_writes(self):
        key = self.shader("Unlit/Texture")
        mat = self.material("Room", key)
        (self.assets / "Test.prefab").write_text(f"guid: {key}")
        with self.assertRaisesRegex(ValueError, "remaining shader reference"):
            repair_shaders(self.assets)
        self.assertIn(key, mat.read_text())
        self.assertTrue((self.assets / "1.shader.meta").exists())

    def test_unknown_dummy_or_missing_shader_fails(self):
        self.material("Lost", "e" * 32)
        with self.assertRaisesRegex(ValueError, "unknown shader reference"):
            repair_shaders(self.assets)
        self.shader("Unknown")
        with self.assertRaisesRegex(ValueError, "unknown dummy"):
            repair_shaders(self.assets)

    def test_scrolling_preserves_properties_and_uses_both_layers(self):
        for name in (SCROLL, TINTED):
            header = 'Properties {\n _MainTex (\n _AdditiveTex (\n _ScrollingSpeedBase (\n _ScrollingSpeedAdditive (\n'
            if name == TINTED:
                header += ' _Color (\n'
            output = effect_source(name, header + "}\n//DummyShaderTextExporter")
            self.assertTrue(output.startswith(header))
            self.assertIn("Blend One One", output)
            self.assertIn("ZWrite Off", output)
            self.assertIn("tex2D(_AdditiveTex", output)
            self.assertEqual("#define SCROLL_TINT" in output, name == TINTED)
        with self.assertRaisesRegex(ValueError, "missing effect properties"):
            effect_source(TINTED, "Properties {}")

    def test_glass_skips_unbound_reflection_without_touching_base(self):
        old = ('"skybox" { TexGen CubeReflect }\n Pass { Blend SrcAlpha OneMinusSrcAlpha }'
               '\n Pass { Blend One One SetTexture [_Reflections] { Matrix [_Reflection] combine texture } }')
        new = modernize_glass(old)
        self.assertNotIn("TexGen", new)
        self.assertIn("Pass { Blend SrcAlpha OneMinusSrcAlpha }", new)
        self.assertNotIn("Blend One One", new)
        with self.assertRaisesRegex(ValueError, "unexpected Glass"):
            modernize_glass("Pass {}")
        key = self.shader("Glass", dummy=False)
        path = self.assets / "1.shader"
        path.write_text('Shader "Glass" {\n' + old)
        self.material("NavMeshTesting", key, "name: _Reflections\nsecond:\n  m_Texture: {fileID: 1}")
        with self.assertRaisesRegex(ValueError, "unexpected reflection binding"):
            repair_shaders(self.assets)
        self.assertIn("TexGen", path.read_text())
