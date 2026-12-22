import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from social_assets import ATLAS, MATERIAL, REMOVED_ASSETS, clean_assets


class SocialAssetsTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.assets = Path(tmp.name)
        self.guids = {}
        for i, name in enumerate((*REMOVED_ASSETS, ATLAS, MATERIAL), start=1):
            self.guids[name] = f"{i:032x}"
            path = self.assets / name
            path.parent.mkdir(exist_ok=True)
            path.touch()
            meta = f"guid: {self.guids[name]}\n"
            if name == ATLAS:
                meta += "second: facebook_0\nname: facebook_0\n"
            (self.assets / (name + ".meta")).write_text(meta)
        (self.assets / MATERIAL).write_text(f"m_Name: facebook\nguid: {self.guids[ATLAS]}\n")
        Image.new("RGBA", (256, 256), "red").save(self.assets / ATLAS)
        self.digest = hashlib.sha256((self.assets / ATLAS).read_bytes()).hexdigest()

    def test_removes_provider_pairs_but_preserves_google_regions_and_guids(self):
        unrelated = self.assets / "Resources/share.png"
        unrelated.write_bytes(b"generic")
        with patch("social_assets.ATLAS_SHA256", self.digest):
            removed = clean_assets(self.assets)
        self.assertEqual(removed, {self.guids[name] for name in REMOVED_ASSETS})
        self.assertEqual(len(removed), 15)
        self.assertEqual(unrelated.read_bytes(), b"generic")
        for name in self.guids:
            self.assertFalse((self.assets / name).exists())
            self.assertFalse((self.assets / (name + ".meta")).exists())
        for name, old in [("Texture2D/GoogleButtons.png", ATLAS), ("Material/GoogleButtons.mat", MATERIAL)]:
            meta = (self.assets / (name + ".meta")).read_text()
            self.assertIn(self.guids[old], meta)
            self.assertNotIn("facebook", meta)
        material = (self.assets / "Material/GoogleButtons.mat").read_text()
        self.assertIn(self.guids[ATLAS], material)
        self.assertNotIn("facebook", material)
        with Image.open(self.assets / "Texture2D/GoogleButtons.png") as atlas:
            self.assertEqual(atlas.size, (256, 256))
            self.assertIsNone(atlas.crop((0, 207, 256, 256)).getbbox())
            self.assertIsNone(atlas.crop((0, 158, 49, 207)).getbbox())
            for rect in ((0, 110, 48, 158), (49, 158, 146, 207)):
                region = atlas.crop(rect)
                self.assertEqual(region.getcolors(), [(region.width * region.height, (255, 0, 0, 255))])

    def test_refuses_unrecognized_atlas_before_removing_any_files(self):
        with self.assertRaisesRegex(ValueError, "unexpected shared"):
            clean_assets(self.assets)
        for name in self.guids:
            self.assertTrue((self.assets / name).is_file())
            self.assertTrue((self.assets / (name + ".meta")).is_file())
