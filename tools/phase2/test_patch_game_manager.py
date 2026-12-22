from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from patch_game_manager import patch


class PatchGameManagerTests(unittest.TestCase):
    def test_patches_only_line_230_and_preserves_line_endings(self):
        for newline in (b"\n", b"\r\n"):
            with self.subTest(newline=newline), TemporaryDirectory() as directory:
                root = Path(directory)
                source, out = root / "GameManager.cs", root / "patched.cs"
                original = b"before" + newline
                original = original * 229 + b"\t\tm_GamePurchased = b;" + newline + b"after"
                source.write_bytes(original)
                patch(source, out)
                self.assertEqual(source.read_bytes(), original)
                self.assertEqual(out.read_bytes(), original.replace(
                    b"\t\tm_GamePurchased = b;", b"\t\tm_GamePurchased = true;", 1))
                self.assertEqual(out.stat().st_mode & 0o777, 0o600)

    def test_rejects_unexpected_or_missing_target_without_creating_output(self):
        for content in (b"short\n", b"before\n" * 229 + b"\t\tm_GamePurchased = true;\n"):
            with self.subTest(content=content[-50:]), TemporaryDirectory() as directory:
                root = Path(directory)
                source, out = root / "GameManager.cs", root / "patched.cs"
                source.write_bytes(content)
                with self.assertRaises(ValueError):
                    patch(source, out)
                self.assertFalse(out.exists())

    def test_refuses_to_overwrite_existing_file_or_source(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source, out = root / "GameManager.cs", root / "patched.cs"
            original = b"before\n" * 229 + b"\tm_GamePurchased = b;\n"
            source.write_bytes(original)
            out.write_bytes(b"existing")
            for destination in (source, out):
                with self.subTest(destination=destination), self.assertRaises(FileExistsError):
                    patch(source, destination)
            self.assertEqual(source.read_bytes(), original)
            self.assertEqual(out.read_bytes(), b"existing")


if __name__ == "__main__":
    unittest.main()
