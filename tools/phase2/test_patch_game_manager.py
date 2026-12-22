from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from patch_game_manager import patch


def fixture(newline=b"\n", declaration=b"private bool m_GamePurchased;",
            assignment=b"m_GamePurchased = b;"):
    lines = [b"before" + newline] * 230
    lines[85] = b"\t" + declaration + newline
    lines[229] = b"\t\t" + assignment + newline
    return b"".join(lines) + b"after"


class PatchGameManagerTests(unittest.TestCase):
    def test_patches_both_lines_in_place_and_preserves_line_endings(self):
        for newline in (b"\n", b"\r\n"):
            with self.subTest(newline=newline), TemporaryDirectory() as directory:
                source = Path(directory) / "GameManager.cs"
                source.write_bytes(fixture(newline))
                source.chmod(0o640)
                patch(source)
                self.assertEqual(source.read_bytes(), fixture(
                    newline, b"private bool m_GamePurchased = true;", b"m_GamePurchased = true;"))
                self.assertEqual(source.stat().st_mode & 0o777, 0o640)
                self.assertEqual(list(Path(directory).iterdir()), [source])

    def test_patches_remaining_line_in_previously_patched_file(self):
        for declaration, assignment in (
            (b"private bool m_GamePurchased;", b"m_GamePurchased = true;"),
            (b"private bool m_GamePurchased = true;", b"m_GamePurchased = b;"),
        ):
            with self.subTest(declaration=declaration), TemporaryDirectory() as directory:
                source = Path(directory) / "GameManager.cs"
                source.write_bytes(fixture(declaration=declaration, assignment=assignment))
                patch(source)
                self.assertEqual(source.read_bytes(), fixture(
                    declaration=b"private bool m_GamePurchased = true;",
                    assignment=b"m_GamePurchased = true;"))

    def test_rejects_unexpected_or_already_patched_input_without_modifying_it(self):
        inputs = (
            b"short\n",
            fixture(declaration=b"private bool somethingElse;"),
            fixture(assignment=b"m_GamePurchased = other;"),
            fixture(declaration=b"private bool m_GamePurchased = true;",
                    assignment=b"m_GamePurchased = true;"),
        )
        for content in inputs:
            with self.subTest(content=content), TemporaryDirectory() as directory:
                source = Path(directory) / "GameManager.cs"
                source.write_bytes(content)
                with self.assertRaises(ValueError):
                    patch(source)
                self.assertEqual(source.read_bytes(), content)


if __name__ == "__main__":
    unittest.main()
