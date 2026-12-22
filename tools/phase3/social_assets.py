"""Remove service-only resources from a private code-import staging directory."""

import hashlib
from pathlib import Path
import re

from PIL import Image


ICONS = ("blue-facebook-social-icon--icon-search-engine-0", "ico_facebook", "ico_twitter", "twitter-icon-89")
REMOVED_ASSETS = (
    "Resources/facebooksettings.asset",
    *(f"Resources/{name}{state}.png" for name in ("facebook", "twitter")
      for state in ("", "_checked", "_disabled")),
    *(f"Sprite/{name}.asset" for name in ICONS),
    *(f"Texture2D/{name}.png" for name in ICONS),
)
ATLAS = "Texture2D/facebook.png"
MATERIAL = "Material/facebook.mat"
ATLAS_SHA256 = "697f56ec2215353324f619a6da084a5d6c872f26e6b40b360f4ff1c6f9d9d0e7"


def clean_assets(assets: Path) -> set[str]:
    """Keep Google buttons' GUIDs and UVs. Return removed GUIDs for scene cleanup."""
    if assets.is_symlink():
        raise ValueError("refusing symlinked Assets directory")
    guids = {}
    for name in (*REMOVED_ASSETS, ATLAS, MATERIAL):
        path, meta = assets / name, assets / (name + ".meta")
        if any(not p.is_file() or p.is_symlink() or p.parent.is_symlink() for p in (path, meta)):
            raise ValueError(f"missing or symlinked social asset or metadata: {name}")
        guid, = re.findall(r"^guid: ([0-9a-f]{32})$", meta.read_text(encoding="utf-8-sig"), re.MULTILINE)
        guids[name] = guid
    if len(set(guids.values())) != len(guids):
        raise ValueError("duplicate GUID in social assets")

    atlas = assets / ATLAS
    material = assets / MATERIAL
    atlas_meta = (assets / (ATLAS + ".meta")).read_bytes()
    material_data = material.read_bytes()
    if (hashlib.sha256(atlas.read_bytes()).hexdigest() != ATLAS_SHA256
            or guids[ATLAS].encode("ascii") not in material_data
            or material_data.count(b"m_Name: facebook") != 1 or atlas_meta.count(b"facebook_0") != 2):
        raise ValueError("unexpected shared button atlas or material")

    # MainMenu and GamePanel both sample the Google controller at (0,110)-(48,158).
    # Blank only the bottom row and the first icon above it, preserving the other
    # Google states and the original 256x256 layout used by the packed sprites.
    new_atlas = atlas.with_name("GoogleButtons.png")
    new_material = material.with_name("GoogleButtons.mat")
    with Image.open(atlas) as image, new_atlas.open("xb") as target:
        image.paste((0, 0, 0, 0), (0, 207, 256, 256))
        image.paste((0, 0, 0, 0), (0, 158, 49, 207))
        image.save(target, format="PNG")
    with new_atlas.with_suffix(".png.meta").open("xb") as target:
        target.write(atlas_meta.replace(b"facebook_0", b"GoogleButtons_0"))
    with new_material.open("xb") as target:
        target.write(material_data.replace(b"m_Name: facebook", b"m_Name: GoogleButtons"))
    with new_material.with_suffix(".mat.meta").open("xb") as target:
        target.write((assets / (MATERIAL + ".meta")).read_bytes())

    for name in guids:
        (assets / name).unlink()
        (assets / (name + ".meta")).unlink()
    return {guids[name] for name in REMOVED_ASSETS}
