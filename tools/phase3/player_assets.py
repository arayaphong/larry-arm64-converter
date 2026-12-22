"""Install shared player build hooks and the original launcher art in a private project."""
import hashlib
from pathlib import Path
import shutil
import zipfile


ICON_SHA256 = "8b379bcde346031e15879f4a6dde18c26b355eb5d69304c5d7a6f6022d6fc4ce"
ICON_NAME = "LauncherIcon.png"


def read_icon(assets, xapk=None):
    existing = assets / ICON_NAME
    if xapk is None and existing.is_file():
        data = existing.read_bytes()
    else:
        if xapk is None:
            archives = list(Path(__file__).resolve().parents[2].glob("*.xapk"))
            if len(archives) != 1:
                raise ValueError("use --xapk to select the original Larry 1.50 XAPK")
            xapk = archives[0]
        with zipfile.ZipFile(xapk) as archive:
            icons = [i for i in archive.infolist() if i.filename == "icon.png"]
            if len(icons) != 1 or icons[0].file_size > 1024 * 1024:
                raise ValueError("expected one small icon.png in the XAPK")
            data = archive.read(icons[0])
    if hashlib.sha256(data).hexdigest() != ICON_SHA256:
        raise ValueError("unexpected launcher icon for Larry 1.50 (449)")
    return data


def install_player_assets(assets, icon):
    (assets / ICON_NAME).write_bytes(icon)
    for script in ("PlayerSplash.cs", "LauncherIcon.cs"):
        shutil.copy2(Path(__file__).with_name(script), assets / "Editor" / script)
