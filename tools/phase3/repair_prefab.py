"""Write a private overlay for the two verified duplicate StoreFrontUI component IDs."""

import argparse
from pathlib import Path
import re
import shutil

import yaml

from audit_export import DOCUMENT, GUID, documents


PREFAB = Path("Assets/Resources/storefrontprefabs/storefrontui.prefab")
OLD_ID = 11495478
NEW_ID = 11495479
# Source MonoBehaviours 448 and 503 were matched by ordered prefab hierarchy.
KEEP_OWNER = 104843
REMAP_OWNER = 114637


def repair_yaml(text):
    headers = list(DOCUMENT.finditer(text))
    if len([h for h in headers if int(h[2]) == OLD_ID]) != 2 or any(int(h[2]) == NEW_ID for h in headers):
        raise ValueError("unexpected duplicate component IDs")
    pointer = re.compile(rf"\bfileID:[ \t]*{OLD_ID}\b")
    slot = re.compile(rf"^([ \t]*-[ \t]*114:[ \t]*\{{fileID:[ \t]*){OLD_ID}(\}}[ \t]*\r?$)", re.MULTILINE)
    if len(pointer.findall(text)) != 2:
        raise ValueError("expected exactly two references to the duplicate component ID")

    edits = []
    components = set()
    owners = set()
    for i, header in enumerate(headers):
        class_id, local_id = int(header[1]), int(header[2])
        end = headers[i + 1].start() if i + 1 < len(headers) else len(text)
        body = text[header.end():end]
        if class_id == 114 and local_id == OLD_ID:
            component, = yaml.load(body, Loader=yaml.CBaseLoader).values()
            owner = int(component["m_GameObject"]["fileID"])
            if owner in components or int(component["m_Script"]["fileID"]) != 0:
                raise ValueError("unexpected duplicate component owner or script reference")
            components.add(owner)
            if owner == REMAP_OWNER:
                edits.append((header.start(2), header.end(2), str(NEW_ID)))
        elif class_id == 1 and local_id in {KEEP_OWNER, REMAP_OWNER}:
            owner, = yaml.load(body, Loader=yaml.CBaseLoader).values()
            matches = [p for p in owner["m_Component"] if p.get("114") == {"fileID": str(OLD_ID)}]
            if len(matches) != 1 or len(slot.findall(body)) != 1 or local_id in owners:
                raise ValueError("unexpected component slot on the verified owner")
            owners.add(local_id)
            if local_id == REMAP_OWNER:
                fixed = slot.sub(rf"\g<1>{NEW_ID}\g<2>", body)
                edits.append((header.end(), end, fixed))
    if components != owners or owners != {KEEP_OWNER, REMAP_OWNER} or len(edits) != 2:
        raise ValueError("duplicate ID does not match the two verified GameObjects")
    for start, end, value in sorted(edits, reverse=True):
        text = text[:start] + value + text[end:]
    return text


def write_overlay(project, out):
    project = project.resolve(strict=True)
    out = out.resolve()
    if out.is_relative_to(project):
        raise ValueError("overlay must not be written into its input project")
    prefab = project / PREFAB
    meta = prefab.with_name(prefab.name + ".meta")
    if prefab.resolve() != prefab or meta.resolve() != meta:
        raise ValueError("refusing a symlinked prefab or meta file")
    fixed = repair_yaml(prefab.read_bytes().decode("utf-8"))
    guid, = GUID.findall(meta.read_text(encoding="utf-8-sig"))
    for path in (project / "Assets").rglob("*"):
        if path != prefab and path.suffix in {".unity", ".prefab", ".asset", ".anim", ".mat", ".controller"}:
            if guid.encode("ascii") in path.read_bytes():
                raise ValueError(f"prefab has an external YAML reference: {path.relative_to(project)}")
    out.mkdir(mode=0o700)
    target = out / PREFAB
    target.parent.mkdir(parents=True)
    target.write_bytes(fixed.encode("utf-8"))
    target_meta = target.with_name(target.name + ".meta")
    shutil.copy2(meta, target_meta)
    repaired = documents(target)
    for local_id, owner in ((OLD_ID, KEEP_OWNER), (NEW_ID, REMAP_OWNER)):
        if (repaired[local_id][1]["m_GameObject"]["fileID"] != str(owner)
                or {"114": {"fileID": str(local_id)}} not in repaired[owner][1]["m_Component"]):
            raise ValueError("repaired owner relationship did not round-trip")
    if target_meta.read_bytes() != meta.read_bytes():
        raise ValueError("prefab meta did not round-trip")
    print(f"Verified private prefab overlay: {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    write_overlay(args.project, args.out)
