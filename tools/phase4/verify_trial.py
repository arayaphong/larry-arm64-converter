"""Read-only checks of a signed, single-file G4a, bar or full APK. Requires UnityPy and Unity AndroidPlayer."""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile

import UnityPy

PACKAGE = "local.larry.reloaded.arm64"
NS = "{http://schemas.android.com/apk/res/android}"
DATA = "assets/bin/Data/"
ABI = "lib/arm64-v8a/"
SOCIAL = {"facebook", "facebook_checked", "facebook_disabled", "facebooksettings",
          "twitter", "twitter_checked", "twitter_disabled"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(*command):
    return subprocess.check_output(command, text=True)


def manifest(xml, *, bar=False, full=False):
    package = PACKAGE + (".full" if full else ".bar" if bar else "")
    root = ET.fromstring(xml)
    sdk = root.find("uses-sdk")
    require(root.get("package") == package and root.get(NS + "versionName") == "1.50"
            and root.get(NS + "versionCode") == "449", "wrong identity or version")
    require(sdk.get(NS + "minSdkVersion") == "31" and sdk.get(NS + "targetSdkVersion") == "36",
            "unexpected SDK range")
    app = root.find("application")
    require(not root.get("split") and root.find("uses-split") is None
            and not any(app.get(NS + k) == "true" for k in ("debuggable", "testOnly", "isSplitRequired")),
            "debug, test-only or split package")
    launchers = [activity for activity in [*app.findall("activity"), *app.findall("activity-alias")]
                 for intent in activity.findall("intent-filter")
                 if any(a.get(NS + "name") == "android.intent.action.MAIN" for a in intent.findall("action"))
                 and any(c.get(NS + "name") == "android.intent.category.LAUNCHER" for c in intent.findall("category"))]
    require(len(launchers) == 1 and launchers[0].get(NS + "exported") == "true", "invalid launcher")
    require(launchers[0].get(NS + "screenOrientation") in {"0", "6", "11", "landscape", "sensorLandscape",
                                                          "userLandscape"}, "expected landscape")
    for provider in app.findall("provider"):
        require(all(a.startswith(package + ".") for a in provider.get(NS + "authorities", "").split(";")),
                "foreign provider authority")
    permissions = {node.get(NS + "name") for node in root if node.tag.startswith("uses-permission")}
    allowed = {package + ".DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION",
               "android.permission.ACCESS_NETWORK_STATE"}
    require(permissions <= allowed, f"unexpected permissions {permissions - allowed}")
    print("launcher", launchers[0].get(NS + "name"), "permissions", sorted(permissions))


def native(z, ndk):
    toolchain = ndk / "toolchains/llvm/prebuilt/linux-x86_64"
    platform = toolchain / "sysroot/usr/lib/aarch64-linux-android/31"
    libraries = {n for n in z.namelist() if n.endswith(".so")}
    require(all(n.startswith(ABI) and "/" not in n[len(ABI):] for n in libraries)
            and all(n.startswith(ABI) for n in z.namelist() if n.startswith("lib/")), "unexpected ABI")
    require({ABI + n for n in ("libunity.so", "libmain.so", "libil2cpp.so")} <= libraries, "missing runtime")
    for name in sorted(libraries):
        with tempfile.NamedTemporaryFile() as tmp:
            tmp.write(z.read(name))
            tmp.flush()
            elf = run(toolchain / "bin/llvm-readelf", "-h", "-lW", "-d", tmp.name)
        require("ELF64" in elf and "AArch64" in elf, f"wrong ELF {name}")
        segments = [line.split() for line in elf.splitlines() if line.strip().startswith("LOAD ")]
        require(segments and all(int(s[-1], 0) >= 16384 and (int(s[1], 0) - int(s[2], 0)) % 16384 == 0
                                 for s in segments), f"16 KB LOAD alignment failed {name}")
        needed = re.findall(r"\(NEEDED\).*?\[([^\]]+)\]", elf)
        require(all(Path(n).name == n and (ABI + n in libraries or (platform / n).is_file()) for n in needed),
                f"unresolved DT_NEEDED in {name}: {needed}")
        print(name, len(segments), "aligned segments", len(needed), "dependencies")


def read_data(z, name):
    path = DATA + name
    try:
        return z.read(path)
    except KeyError:
        pass
    parts = [p for p in z.namelist() if p.startswith(path + ".split")]
    require(parts, "missing " + name)
    return b"".join(z.read(path + ".split" + str(i)) for i in range(len(parts)))


def check_objects(z, manager):
    # The Unity 6 Android player maps keys to individual serialized files by external ID.
    externals = manager.assets_file.externals
    required = collections.defaultdict(set)
    for _, ref in manager.read().m_Container:
        require(0 < ref.m_FileID <= len(externals) and ref.m_PathID != 0, "invalid resource reference")
        required[externals[ref.m_FileID - 1].path].add(ref.m_PathID)
    clips = 0
    for name, ids in required.items():
        asset = UnityPy.load(read_data(z, name))
        objects = {o.path_id: o for o in asset.objects}
        require(ids <= objects.keys(), f"missing object in {name}")
        for path_id in ids:
            obj = objects[path_id]
            if obj.type.name == "AudioClip":
                stream = obj.read().m_Resource
                if stream and stream.m_Source:
                    data = read_data(z, stream.m_Source)
                    require(stream.m_Size > 0 and 0 <= stream.m_Offset <= len(data) - stream.m_Size,
                            f"truncated audio in {name}")
                clips += 1
    print(len(required), "resource files resolved,", clips, "audio clips")


def check_levels(z, *, full=False):
    """Follow Unity 6 scene references in the actual APK, independent of the editor inventory."""
    tables = {}

    def resolve(obj, ref, kind):
        require(ref.m_PathID and 0 <= ref.m_FileID <= len(obj.assets_file.externals),
                f"invalid {kind} reference")
        if ref.m_FileID == 0:
            name = "local file"
            target = obj.assets_file.objects.get(ref.m_PathID)
        else:
            name = obj.assets_file.externals[ref.m_FileID - 1].path
            if name not in tables:
                env = UnityPy.load(read_data(z, name))
                tables[name] = {o.path_id: o for o in env.objects}
            target = tables[name].get(ref.m_PathID)
        require(target and target.type.name == kind, f"missing {kind} in {name}")
        return target

    doors = {
        7: ("Door", b"Room110BarInterior", {"FromBarInterior", "BarExteriorBG", "Au_100_BarExterior"}),
        8: ("BarExterior", b"Room100BarExterior", {"LeftyScript", "BarStools", "BarInteriorBG", "Au_110_BarInt"}),
    }
    for index in range(51) if full else doors:
        data = read_data(z, f"level{index}")
        objects = UnityPy.load(data).objects
        names = {o.read().m_Name for o in objects if o.type.name == "GameObject"}
        require(names, f"no game objects in level{index}")
        if index in doors:
            door, destination, required = doors[index]
            require((required | {"WalkArea"}) <= names, f"missing bar objects in level{index}")
        counts = collections.Counter()
        destinations = 0
        for obj in objects:
            if obj.type.name == "MonoBehaviour":
                # Only decode the common header. Player scripts append custom serialized fields.
                component = obj.read(check_read=False)
                resolve(obj, component.m_Script, "MonoScript")
                if index in doors and component.m_Enabled and destination in obj.get_raw_data():
                    if component.m_GameObject.deref().read().m_Name == door:
                        destinations += 1
                counts["scripts"] += 1
            elif obj.type.name == "AudioSource":
                resolve(obj, obj.read().m_Resource, "AudioClip")
                counts["clips"] += 1
            elif obj.type.name == "MeshRenderer":
                for ref in obj.read().m_Materials:
                    material = resolve(obj, ref, "Material")
                    resolve(material, material.read().m_Shader, "Shader")
                    counts["materials"] += 1
        if index in doors:
            require(destinations and counts["clips"] and counts["materials"], f"incomplete level{index}")
            counts["door scripts naming destination"] = destinations
        print(f"level{index}", len(names), "object names", len(data), "bytes", dict(counts))


def check_order(actual, expected, *, bar=False, full=False):
    require(len(expected) == 51 and [s["buildIndex"] for s in expected] == list(range(51)), "bad mapping")
    count = 51 if full else 9 if bar else 8
    require(actual == [s["originalPath"] for s in expected[:count]], "unexpected player scene list")


def content(z, scenes, catalog, plan, *, bar=False, full=False):
    env = UnityPy.load(read_data(z, "globalgamemanagers"))
    settings, = [o.read() for o in env.objects if o.type.name == "BuildSettings"]
    manager, = [o for o in env.objects if o.type.name == "ResourceManager"]
    resources = manager.read()
    expected = json.loads(scenes.read_text())
    check_order(settings.scenes, expected, bar=bar, full=full)
    require(settings.m_GraphicsAPIs == [11] and settings.m_Version == "6000.3.28f1", "wrong renderer or Unity")
    if bar or full:
        check_levels(z, full=full)
    if not full:
        for i in range(7 if bar else 8):
            require(read_data(z, f"level{i}"), "empty scene")
    keys = {json.loads(row)["key"] for row in catalog.read_text().splitlines()}
    storefront = set(json.loads(plan.read_text())["excludedResources"])
    require(len(keys) == 7022 and len(storefront) == 6 and all(k.startswith("storefrontprefabs/") for k in storefront),
            "unexpected source catalog")
    excluded = SOCIAL | storefront
    entries = collections.Counter(k for k, ref in resources.m_Container if ref.m_PathID != 0)
    missing = keys - entries.keys()
    require(missing == excluded, f"unexpected omissions or retained keys {sorted(missing ^ excluded)[:20]}")
    check_objects(z, manager)
    print(len(settings.scenes), "scenes", len(entries), "unique keys", entries.total(), "references",
          len(excluded), "intentional omissions")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("apk", "android_player", "scenes", "catalog", "plan"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--cert-sha256", required=True)
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument("--full", action="store_true", help="require the full 51-scene Android package")
    profile.add_argument("--bar", action="store_true", help="require the separate nine-scene bar trial")
    args = parser.parse_args()
    apk = args.apk.resolve()
    sdk = args.android_player / "SDK"
    os.environ["JAVA_HOME"] = str(args.android_player / "OpenJDK")
    bt = sdk / "build-tools/36.0.0"
    verified = run(bt / "apksigner", "verify", "--verbose", "--print-certs", apk)
    require(re.search(r"Verified using v[23] scheme .*: true", verified)
            and "Number of signers: 1\n" in verified
            and re.findall(r"Signer #1 certificate SHA-256 digest: ([a-f0-9]{64})", verified)
            == [args.cert_sha256.lower()], "signature or certificate mismatch")
    run(bt / "zipalign", "-c", "-P", "16", "4", apk)
    manifest(run(sdk / "cmdline-tools/latest/bin/apkanalyzer", "manifest", "print", apk), bar=args.bar, full=args.full)
    with zipfile.ZipFile(apk) as z:
        require(len(set(z.namelist())) == len(z.namelist()) and z.testzip() is None, "bad ZIP")
        require(not any(n.lower().endswith((".obb", ".aab", ".apk", ".apks")) for n in z.namelist()),
                "nested payload")
        native(z, args.android_player / "NDK")
        content(z, args.scenes, args.catalog, args.plan, bar=args.bar, full=args.full)
    with apk.open("rb") as stream:
        print(hashlib.file_digest(stream, "sha256").hexdigest(), apk.name)


if __name__ == "__main__":
    main()
