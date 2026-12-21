"""Verify and stage the known v1.50 XAPK for Phase 1; does not build an APK."""

import argparse
from collections import Counter, defaultdict
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import struct
import subprocess
from xml.etree import ElementTree
import zipfile

import UnityPy


PACKAGE = "com.replay.LeisureSuitLarry"
APK = f"{PACKAGE}.apk"
OBB_NAME = f"main.449.{PACKAGE}.obb"
OBB = f"Android/obb/{PACKAGE}/{OBB_NAME}"
DATA = "assets/bin/Data/"
UNITY = b"4.7.2f1\0"
IDENTITIES = {
    "XAPK": (344618916, "fc9d74af17c00748e625f146ff0879b7c73763becc084a3106e34805f679b9ee"),
    "APK": (18112269, "00ca74ae25d01d0f72e18b97c1b8663a675877386650ce71f76fa0c9167e2af5"),
    "OBB": (326447979, "ccfe265aa76b99ff936fe9accc878b28ced0eef7b19342be0c457c37732cd6ad"),
}
ARCHIVE_LIMITS = {"XAPK": (4, 344618262), "APK": (273, 48734023), "OBB": (14805, 1146268280)}
SPLIT = re.compile(r"(sharedassets\d+\.assets)\.split(\d+)")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_identity(kind, size, digest):
    expected_size, expected_digest = IDENTITIES[kind]
    require((size, digest) == (expected_size, expected_digest),
            f"{kind}: expected {expected_size} bytes and SHA-256 {expected_digest}; got {size}, {digest}")


def zip_members(archive, kind):
    entries = archive.infolist()
    require((len(entries), sum(i.file_size for i in entries)) == ARCHIVE_LIMITS[kind],
            f"{kind}: unexpected member count or uncompressed size")
    members = {}
    for info in entries:
        name = info.orig_filename
        path = PurePosixPath(name)
        require(name == info.filename == path.as_posix() and not path.is_absolute()
                and ".." not in path.parts and all(ord(c) >= 32 and c not in "\\:" for c in name),
                f"{kind}: unsafe member path {name!r}")
        require(not info.is_dir() and stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG)
                and not info.flag_bits & 1 and name not in members,
                f"{kind}: unsupported or duplicate ZIP entry {name!r}")
        members[name] = info
    for name in members:
        require(not any(str(p) in members for p in PurePosixPath(name).parents),
                f"{kind}: file/directory collision at {name!r}")
    return members


def describe(kind, name):
    if not name.startswith(DATA):
        return "archiveMember", kind + "/" + name, None
    base = name.removeprefix(DATA)
    if match := SPLIT.fullmatch(base):
        return "split", DATA + match[1], int(match[2])
    if base == "mainData" or re.fullmatch(r"level\d+|sharedassets\d+\.assets|[0-9a-f]{32}", base):
        return "serialized", name, None
    if base.endswith(".resS"):
        return "resourceStream", name, None
    return "playerData", name, None


def read_member(archive, kind, info, target=None):
    name = info.filename
    digest = hashlib.sha256()
    size = 0
    if target is not None:
        target.parent.mkdir(parents=True, exist_ok=True)
    with archive.open(info) as source, (
        target.open("xb") if target is not None else nullcontext()
    ) as dest:
        while chunk := source.read(1024 * 1024):
            size += len(chunk)
            require(size <= info.file_size, f"{kind}: member exceeds declared size: {name}")
            digest.update(chunk)
            if dest is not None:
                dest.write(chunk)
    require(size == info.file_size, f"{kind}: size mismatch: {name}")
    file_kind, logical, index = describe(kind, name)
    return {
        "sourceArchive": kind, "relativePath": name, "bytes": size, "crc32": f"{info.CRC:08x}",
        "sha256": digest.hexdigest(), "kind": file_kind, "logicalContainer": logical, "splitIndex": index,
    }


def check_manifest(xapk_manifest, apk, apkanalyzer):
    require(
        (xapk_manifest.get("package_name"), xapk_manifest.get("version_name"),
         xapk_manifest.get("version_code")) == (PACKAGE, "1.50", "449")
        and xapk_manifest.get("split_apks") == [{"file": APK, "id": "base"}]
        and [row.get("file") for row in xapk_manifest.get("expansions", [])] == [OBB],
        "unexpected XAPK manifest identity or payload",
    )
    xml = subprocess.check_output([str(apkanalyzer), "manifest", "print", str(apk)], timeout=60)
    manifest = ElementTree.fromstring(xml)
    ns = "{http://schemas.android.com/apk/res/android}"
    sdk = manifest.find("uses-sdk")
    actual = (manifest.get("package"), manifest.get(ns + "versionName"), manifest.get(ns + "versionCode"),
              sdk.get(ns + "minSdkVersion") if sdk is not None else None,
              sdk.get(ns + "targetSdkVersion") if sdk is not None else None)
    require(actual == (PACKAGE, "1.50", "449", "9", "19"), f"unexpected APK manifest identity: {actual}")
    return dict(zip(("packageName", "versionName", "versionCode", "minSdk", "targetSdk"), actual))


def check_header(path):
    size = path.stat().st_size
    with path.open("rb") as source:
        header = source.read(28)
    require(len(header) == 28 and header[20:] == UNITY, f"{path.name}: unexpected Unity header/version")
    metadata_size, declared_size, format_version, data_offset = struct.unpack_from(">4I", header)
    require(format_version == 9 and size == declared_size and 28 <= data_offset <= size
            and 0 < metadata_size <= data_offset - 20,
            f"{path.name}: invalid Unity file length, format or metadata range")


def join_splits(parts, target):
    ordered = sorted(parts, key=lambda part: part[0])
    require([index for index, _ in ordered] == list(range(len(ordered))),
            f"{target.name}: missing or duplicate split index")
    with target.open("xb") as dest:
        for _, piece in ordered:
            with piece.open("rb") as source:
                shutil.copyfileobj(source, dest)
    check_header(target)
    for _, piece in ordered:
        piece.unlink()


def read_scenes(data):
    env = UnityPy.load(str(data / "mainData"))
    settings = [obj for obj in env.objects if obj.type.name == "BuildSettings"]
    require(len(settings) == 1, f"expected one BuildSettings object, got {len(settings)}")
    levels = settings[0].read().levels
    require(len(levels) == len(set(levels)) == 51, "expected 51 unique BuildSettings scene paths")
    require(all(p.startswith("Assets/") and p.endswith(".unity") for p in levels), "invalid scene path")
    anchors = {0: "sceneLoader", 1: "Startup", 2: "MainMenu", 3: "AgeVerification", 4: "Credits",
               5: "GameSceneList", 6: "Tutorial", 7: "Room100BarExterior", 8: "Room110BarInterior",
               50: "Room900LarryFactory"}
    require(all(PurePosixPath(levels[i]).stem == scene for i, scene in anchors.items()),
            "BuildSettings order differs from known scene anchors")
    rows = []
    for i, path in enumerate(levels):
        source = "mainData" if i == 0 else f"level{i-1}"
        require((data / source).is_file(), f"missing scene container: {source}")
        rows.append({"buildIndex": i, "sourceFile": source, "originalPath": path,
                     "sceneName": PurePosixPath(path).stem, "exportedPath": None, "targetPath": None})
    return rows


def write_json(path, value):
    with path.open("x", encoding="utf-8") as file:
        json.dump(value, file, ensure_ascii=False, indent=2)
        file.write("\n")


def audit(xapk, work, reports, apkanalyzer):
    require(xapk.is_file() and not xapk.is_symlink(), "XAPK must be a regular, non-symlink file")
    size = xapk.stat().st_size
    require(size == IDENTITIES["XAPK"][0], f"XAPK: unexpected size {size}")
    with xapk.open("rb") as file:
        original_digest = hashlib.file_digest(file, "sha256").hexdigest()
    check_identity("XAPK", size, original_digest)
    work.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    require(shutil.disk_usage(work.parent).free >= 40 * 1024**3, "need 40 GiB free for Phase 1 preflight")
    work.mkdir(mode=0o700)
    reports.mkdir(parents=True, exist_ok=True, mode=0o700)
    apk, obb = work / "raw" / APK, work / "raw" / OBB_NAME
    with zipfile.ZipFile(xapk) as outer:
        members = zip_members(outer, "XAPK")
        destinations = {APK: apk, OBB: obb}
        require(set(members) == set(destinations) | {"icon.png", "manifest.json"}, "unexpected XAPK layout")
        rows = [read_member(outer, "XAPK", info, destinations.get(name)) for name, info in members.items()]
        manifest = json.loads(outer.read("manifest.json"))
    for kind, name in (("APK", APK), ("OBB", OBB)):
        row = next(row for row in rows if row["relativePath"] == name)
        check_identity(kind, row["bytes"], row["sha256"])
    android = check_manifest(manifest, apk, apkanalyzer)

    data = work / "data" / DATA
    splits = defaultdict(list)
    containers = set()
    with zipfile.ZipFile(apk) as az, zipfile.ZipFile(obb) as oz:
        apks, obbs = zip_members(az, "APK"), zip_members(oz, "OBB")
        overlap = set(apks) & set(obbs)
        require(not overlap, f"APK/OBB path collision: {sorted(overlap)}")
        require(all(name.startswith(DATA) for name in obbs), "OBB has unexpected non-Unity entries")
        for kind, archive, members in (("APK", az, apks), ("OBB", oz, obbs)):
            for name, info in members.items():
                target = work / "data" / name if name.startswith(DATA) else None
                row = read_member(archive, kind, info, target)
                rows.append(row)
                if row["kind"] == "split":
                    splits[row["logicalContainer"]].append((row["splitIndex"], target))
                elif row["kind"] == "serialized":
                    check_header(target)
                    containers.add(name)
    for name, parts in splits.items():
        require(name not in containers, f"split group collides with existing container: {name}")
        join_splits(parts, work / "data" / name)
        containers.add(name)

    names = {name.removeprefix(DATA) for name in containers}
    fixed_names = {"mainData"} | {f"level{i}" for i in range(50)} | {f"sharedassets{i}.assets" for i in range(51)}
    require(fixed_names <= names and len(names) == 7117
            and all(re.fullmatch(r"[0-9a-f]{32}", name) for name in names - fixed_names),
            "unexpected set of logical Unity containers")
    require(len(splits) == 50 and (data / "sharedassets43.assets").is_file()
            and DATA + "sharedassets43.assets" not in splits, "unexpected shared assets split layout")
    require(len(list((data / "Managed").glob("*.dll"))) == 16, "expected 16 managed assemblies")
    streams = [row for row in rows if row["sourceArchive"] == "OBB" and row["kind"] == "resourceStream"]
    require(len(streams) == 6868 and sum(row["bytes"] for row in streams) == 189120442
            and all(row["relativePath"].removeprefix(DATA).removesuffix(".resS") in names for row in streams),
            "unexpected OBB resource stream layout")
    scenes = read_scenes(data)
    with xapk.open("rb") as file:
        require(hashlib.file_digest(file, "sha256").hexdigest() == original_digest, "XAPK changed during audit")
    write_json(reports / "inventory.json", rows)
    write_json(reports / "scenes.json", scenes)
    write_json(reports / "input.json", {"status": "PASS", "android": android, "unityVersion": UNITY[:-1].decode(),
              "archives": {kind: {"bytes": value[0], "sha256": value[1], "members": ARCHIVE_LIMITS[kind][0]}
                           for kind, value in IDENTITIES.items()},
              "archiveOverlap": sorted(overlap), "logicalContainers": len(names), "splitGroups": len(splits),
              "obbKinds": dict(Counter(row["kind"] for row in rows if row["sourceArchive"] == "OBB")),
              "sceneCount": len(scenes)})
    print(f"PASS: {len(rows):,} ZIP entries, {len(names):,} Unity containers, {len(scenes)} scenes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xapk", type=Path)
    parser.add_argument("--work", type=Path, required=True, help="new directory for local staging")
    parser.add_argument("--reports", type=Path, required=True, help="local report directory")
    parser.add_argument("--apkanalyzer", type=Path, required=True)
    args = parser.parse_args()
    try:
        audit(args.xapk, args.work, args.reports, args.apkanalyzer.resolve())
    except (ValueError, OSError, zipfile.BadZipFile, ElementTree.ParseError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Phase 1 input audit failed: {error}\n")


if __name__ == "__main__":
    main()
