from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from patch_game_manager import patch


class PatchGameManagerTests(unittest.TestCase):
    def test_patches_only_line_230_and_preserves_line_endings(self):
        for newline in (b"\n", b"\r\n"):
            with self.subTest(newline=newline), TemporaryDirectory() as directory:
                source = Path(directory) / "GameManager.cs"
                original = b"before" + newline
                original = original * 229 + b"\t\tm_GamePurchased = b;" + newline + b"after"
                source.write_bytes(original)
                source.chmod(0o640)
                patch(source)
                self.assertEqual(source.read_bytes(), original.replace(
                    b"\t\tm_GamePurchased = b;", b"\t\tm_GamePurchased = true;", 1))
                self.assertEqual(source.stat().st_mode & 0o777, 0o640)
                self.assertEqual(list(Path(directory).iterdir()), [source])

    def test_rejects_unexpected_or_missing_target_without_modifying_input(self):
        for content in (b"short\n", b"before\n" * 229 + b"\t\tm_GamePurchased = true;\n"):
            with self.subTest(content=content[-50:]), TemporaryDirectory() as directory:
                source = Path(directory) / "GameManager.cs"
                source.write_bytes(content)
                with self.assertRaises(ValueError):
                    patch(source)
                self.assertEqual(source.read_bytes(), content)


if __name__ == "__main__":
    unittest.main()
