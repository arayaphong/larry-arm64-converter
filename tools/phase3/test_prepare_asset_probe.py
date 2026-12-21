from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from prepare_asset_probe import asset_plan, PREFAB


class PrepareAssetProbeTests(unittest.TestCase):
    def test_selects_overlay_and_omits_code_and_its_importers(self):
        with TemporaryDirectory() as work:
            export, overlay = Path(work) / "raw", Path(work) / "overlay"
            for root in (export, overlay):
                prefab = root / PREFAB
                prefab.parent.mkdir(parents=True)
                prefab.write_text(root.name)
                prefab.with_name(prefab.name + ".meta").write_text("unchanged")
            scripts = {Path("Assets/Game.cs"), Path("Assets/Plugin.dll")}
            for path in scripts:
                file = export / path
                file.write_bytes(b"synthetic executable")
                file.with_name(file.name + ".meta").touch()
            plan, excluded = asset_plan(export, overlay)
            self.assertEqual(excluded, scripts)
            self.assertEqual(plan, {PREFAB: overlay / PREFAB,
                                    PREFAB.with_name(PREFAB.name + ".meta"): overlay / PREFAB.with_name(
                                        PREFAB.name + ".meta")})
            (overlay / PREFAB.with_name(PREFAB.name + ".meta")).write_text("different")
            with self.assertRaisesRegex(ValueError, "changed the original metadata"):
                asset_plan(export, overlay)

    def test_refuses_unreviewed_asset_suffix(self):
        with TemporaryDirectory() as work:
            export = Path(work)
            (export / "Assets").mkdir()
            (export / "Assets/Unexpected.asmdef").touch()
            with self.assertRaisesRegex(ValueError, "unreviewed asset type"):
                asset_plan(export, export / "overlay")
