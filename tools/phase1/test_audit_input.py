import io
from pathlib import Path
import stat
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

from audit_input import ARCHIVE_LIMITS, UNITY, check_header, join_splits, read_member, zip_members


class PhaseOneAuditTests(unittest.TestCase):
    def test_rejects_noncanonical_paths_and_symlink(self):
        names = ["../escaped", "/absolute", "safe/../escaped", "safe//duplicate", r"safe\escaped", "link"]
        for name in names:
            with self.subTest(name=name), zipfile.ZipFile(io.BytesIO(), "w") as archive:
                entry = zipfile.ZipInfo(name)
                if name == "link":
                    entry.create_system = 3
                    entry.external_attr = (stat.S_IFLNK | 0o777) << 16
                archive.writestr(entry, b"target")
                with patch.dict(ARCHIVE_LIMITS, {"fixture": (1, 6)}):
                    with self.assertRaisesRegex(ValueError, "unsafe|unsupported"):
                        zip_members(archive, "fixture")

    def test_reports_crc_mismatch(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("member", b"test-crc")
        corrupted = buffer.getvalue().replace(b"test-crc", b"fail-crc", 1)
        with zipfile.ZipFile(io.BytesIO(corrupted)) as archive:
            with self.assertRaisesRegex(zipfile.BadZipFile, "Bad CRC"):
                read_member(archive, "fixture", archive.getinfo("member"))

    def test_splits_join_numerically_and_validate_the_header(self):
        payload = bytes(range(1, 11))
        header = struct.pack(">4I", 8, 28 + len(payload), 9, 28) + b"\0" * 4 + UNITY
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            parts = []
            for index in reversed(range(11)):
                part = root / f"sharedassets0.assets.split{index}"
                part.write_bytes(header if index == 0 else payload[index - 1:index])
                parts.append((index, part))
            target = root / "sharedassets0.assets"
            with self.assertRaisesRegex(ValueError, "missing or duplicate"):
                join_splits(parts[:2] + parts[3:], target)
            self.assertFalse(target.exists())
            join_splits(parts, target)
            self.assertEqual(target.read_bytes(), header + payload)
            self.assertTrue(all(not part.exists() for _, part in parts))
            target.write_bytes(header + payload[:-1])
            with self.assertRaisesRegex(ValueError, "invalid Unity file length"):
                check_header(target)


if __name__ == "__main__":
    unittest.main()
