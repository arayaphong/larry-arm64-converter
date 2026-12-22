from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from social_scenes import clean_scenes


SCENE = """%YAML 1.1
%TAG !u! tag:unity3d.com,2011:
--- !u!4 &10
Transform:
  m_GameObject: {fileID: 1}
  m_Children:
  - {fileID: 20}
  - {fileID: 30}
--- !u!114 &11
MonoBehaviour:
  m_Share: {fileID: 2}
  m_Play: {fileID: 3}
--- !u!1 &2
GameObject:
  m_Name: Share
  m_Component:
  - 4: {fileID: 20}
--- !u!4 &20
Transform:
  m_GameObject: {fileID: 2}
  m_Children:
  - {fileID: 40}
--- !u!1 &4
GameObject:
  m_Name: Label
  m_Component:
  - 4: {fileID: 40}
  - 114: {fileID: 41}
--- !u!4 &40
Transform:
  m_GameObject: {fileID: 4}
  m_Children: []
--- !u!114 &41
MonoBehaviour:
  m_GameObject: {fileID: 4}
  m_Script: {fileID: 11500000, guid: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa, type: 3}
--- !u!4 &30
Transform:
  m_GameObject: {fileID: 3}
  m_RootOrder: 1
  m_Children: []
"""


class SocialSceneTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.assets = Path(work.name)
        self.path = self.assets / "Example.unity"
        rules = {Path(self.path.name): ({2: "Share"}, {11: ("m_Share",)}, 5)}
        patcher = patch("social_scenes.EDITS", rules)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_removes_subtree_and_repairs_kept_sibling_order(self):
        self.path.write_text(SCENE)
        self.assertEqual(clean_scenes(self.assets, {"a" * 32}), {Path(self.path.name)})
        result = self.path.read_text()
        self.assertNotIn("Share", result)
        self.assertNotIn("Label", result)
        self.assertNotIn("m_Script", result)
        self.assertIn("m_Play: {fileID: 3}", result)
        self.assertIn("m_Children:\n  - {fileID: 30}\n", result)
        self.assertIn("m_RootOrder: 0", result)

    def test_empty_child_list_remains_an_array(self):
        self.path.write_text(SCENE.replace("  - {fileID: 30}\n", ""))
        clean_scenes(self.assets, set())
        self.assertIn("m_Children: []\n--- !u!114 &11", self.path.read_text())

    def test_does_not_write_on_unexpected_ownership_or_surviving_references(self):
        for scene in (
            SCENE.replace("m_Name: Share", "m_Name: Other"),
            SCENE.replace("m_Share: {fileID: 2}", "m_Share: {fileID: 3}"),
            SCENE.replace("m_Play: {fileID: 3}", "m_Play: {fileID: 41}"),
            SCENE + "  sprite: {fileID: 10, guid: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa, type: 3}\n",
        ):
            with self.subTest(), self.assertRaises(ValueError):
                self.path.write_text(scene)
                clean_scenes(self.assets, {"a" * 32})
            self.assertEqual(self.path.read_text(), scene)
