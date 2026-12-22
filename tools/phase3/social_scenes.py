"""Remove the two sharing integrations from a private copy of the verified Unity 4 YAML."""

from pathlib import Path
import re

import yaml


# AssetRipper 2.0.0 preserves these local IDs across both audited exports.
# Each entry identifies the roots to remove, serialized fields to drop by
# MonoBehaviour ID, and expected total documents in the removed subtrees.
EDITS = {
    Path("ScenesGUI/Startup.unity"): (
        {4: "Facebook", 8: "Twitter"},
        {55: ("isSharing", "isInited", "isReady"), 56: ("m_achievementShareText", "shareAutomatic")},
        6,
    ),
    Path("ScenesGUI/MainMenu.unity"): (
        {66: "8_facebook", 102: "9_twitter", 94: "TwitterPin", 101: "ArrowV"},
        {470: ("m_facebook", "m_twitter", "m_arrow")},
        82,
    ),
    Path("GameObject/AchievementPanel.prefab"): (
        {154010: "ShareButton", 105782: "OptionA"},
        {11424449: ("m_ShareButtonText", "m_PickButton", "icon_twitter", "icon_facebook")},
        29,
    ),
}

HEADER = re.compile(r"^--- !u!(\d+) &(-?\d+)\r?\n", re.MULTILINE)
LOCAL = re.compile(r"\{fileID: (-?\d+)\}")
GUID = re.compile(r"\bguid: ([a-f0-9]{32})\b")


def _replace_once(text, pattern, replacement):
    updated, count = re.subn(pattern, replacement, text, flags=re.MULTILINE)
    if count != 1:
        raise ValueError("unexpected Unity YAML layout for a social edit")
    return updated


def _subtrees(docs, transforms, roots):
    # Follow Transform ownership to remove all descendants, including controls,
    # callbacks and renderers inside the Twitter PIN dialog.
    removed = set()
    for local_id, name in roots.items():
        if local_id not in docs or docs[local_id][0] != 1 or docs[local_id][1]["m_Name"] != name:
            raise ValueError(f"missing expected social object {name}")
    pending = [i for i, d in transforms.items() if int(d["m_GameObject"]["fileID"]) in roots]
    while pending:
        transform_id = pending.pop()
        transform = transforms[transform_id]
        owner = int(transform["m_GameObject"]["fileID"])
        if owner in removed:
            raise ValueError("repeated GameObject in social hierarchy")
        removed.add(owner)
        for component in docs[owner][1]["m_Component"]:
            ref, = component.values()
            component_id = int(ref["fileID"])
            if component_id in removed or int(docs[component_id][1]["m_GameObject"]["fileID"]) != owner:
                raise ValueError("invalid social component ownership")
            removed.add(component_id)
        if transform_id not in removed:
            raise ValueError("unowned Transform in social hierarchy")
        pending.extend(int(child["fileID"]) for child in transform["m_Children"])
    return removed


def _prune(text, roots, fields, expected_count, excluded_guids):
    # Parse only for inspection. Re-serializing Unity's YAML changes unrelated fields.
    headers = list(HEADER.finditer(text))
    docs, raw = {}, {}
    for i, header in enumerate(headers):
        kind, local_id = map(int, header.groups())
        if local_id in docs:
            raise ValueError("duplicate Unity local ID")
        end = headers[i + 1].start() if i + 1 < len(headers) else len(text)
        raw[local_id] = text[header.start():end]
        body, = yaml.load(text[header.end():end], Loader=yaml.CBaseLoader).values()
        docs[local_id] = kind, body
    transforms = {i: d for i, (kind, d) in docs.items() if kind == 4}
    removed = _subtrees(docs, transforms, roots)
    if len(removed) != expected_count or not removed.issuperset(roots):
        raise ValueError("unexpected social subtree size")

    for local_id, names in fields.items():
        if local_id in removed or local_id not in docs or docs[local_id][0] != 114:
            raise ValueError("missing retained behaviour with social fields")
        for name in names:
            value = docs[local_id][1].get(name)
            if isinstance(value, dict) and int(value["fileID"]) not in removed:
                raise ValueError(f"social field {name} points outside the removed hierarchy")
            raw[local_id] = _replace_once(raw[local_id], rf"^  {name}: [^\n]*\n", "")

    for local_id, transform in transforms.items():
        if local_id in removed:
            continue
        children = [int(child["fileID"]) for child in transform["m_Children"]]
        kept = [child for child in children if child not in removed]
        if kept == children:
            continue
        for order, child in enumerate(kept):
            old = transforms[child]["m_RootOrder"]
            raw[child] = _replace_once(raw[child], rf"^  m_RootOrder: {old}(?=\r?$)", f"  m_RootOrder: {order}")
        for child in removed.intersection(children):
            raw[local_id] = _replace_once(raw[local_id], rf"^  - \{{fileID: {child}\}}\r?\n", "")
        if not kept:
            raw[local_id] = _replace_once(raw[local_id], r"^  m_Children:(?=\r?$)", "  m_Children: []")

    # Delete whole documents, retaining the original headers for all others.
    result = text[:headers[0].start()] + "".join(body for i, body in raw.items() if i not in removed)
    if removed.intersection(map(int, LOCAL.findall(result))) or excluded_guids.intersection(GUID.findall(result)):
        raise ValueError("retained object references a removed social dependency")
    return result


def clean_scenes(assets: Path, excluded_guids: set[str]) -> set[Path]:
    changes = {}
    for relative, (roots, fields, count) in EDITS.items():
        path = assets / relative
        if path.resolve(strict=True) != path.absolute():
            raise ValueError(f"symlink in scene path: {relative}")
        text = path.read_bytes().decode("utf-8")
        changes[relative] = _prune(text, roots, fields, count, excluded_guids)
    for relative, text in changes.items():
        (assets / relative).write_bytes(text.encode("utf-8"))
    return set(changes)
