"""Audit two private AssetRipper exports against the verified native inputs."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from functools import lru_cache
import json
import math
from pathlib import Path
import re
import sqlite3
import struct
import subprocess

import yaml
from PIL import Image
from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator

from export_project import project_root
from index_assets import PILOT_COUNTS, load_file, resolve
from pilot_fields import fingerprint, read_component


DOCUMENT = re.compile(r"^--- !u!(\d+) &(-?\d+)(?: stripped)?\r?$", re.MULTILINE)
GUID = re.compile(r"\bguid: ([0-9a-f]{32})(?![0-9a-f])")
TIME_CREATED = re.compile(r"^timeCreated: \d+\r?$", re.MULTILINE)
IMPORTED_IDS = {"AudioClip": 8300000, "Texture2D": 2800000, "TextAsset": 4900000,
                "MonoScript": 11500000, "Shader": 4800000}
SUFFIX_TYPE = {".mp3": "AudioClip", ".wav": "AudioClip", ".png": "Texture2D",
               ".txt": "TextAsset", ".bytes": "TextAsset", ".mat": "Material", ".anim": "AnimationClip",
               ".shader": "Shader"}
YAML_ASSET_TYPES = {"Material", "Mesh", "AnimationClip", "Avatar", "Sprite"}
# The pinned exporter preserves path IDs for objects in the two engine collections.
BUILTIN_GUIDS = {"unity default resources": "0000000000000000e000000000000000",
                 "Resources/unity_builtin_extra": "0000000000000000f000000000000000"}
BUILTIN_CONTAINERS = {guid: container for container, guid in BUILTIN_GUIDS.items()}
TEXTURE_POINTER = re.compile(r"m_SavedProperties\.m_TexEnvs\[(\d+)\]\[1\]\.m_Texture")
NATIVE_EXPORT_POINTERS = re.compile(r"m_Mesh|m_Shader|m_Materials\[\d+\]|" + TEXTURE_POINTER.pattern)
MATERIAL_PROPERTIES = ("m_TexEnvs", "m_Floats", "m_Colors")
PACKED_TYPES = {"UInt8": "B", "SInt8": "b", "bool": "?", "char": "B",
                "short": "h", "SInt16": "h", "UInt16": "H", "unsigned short": "H",
                "int": "i", "SInt32": "i", "UInt32": "I", "unsigned int": "I",
                "long long": "q", "SInt64": "q", "UInt64": "Q", "unsigned long long": "Q",
                "float": "f", "double": "d"}


def jsonl(path, rows):
    with path.open("x", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=True) + "\n")


class MaterialLoader(yaml.CBaseLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep=deep)
        for key_node, value_node in node.value:
            if key_node.value not in MATERIAL_PROPERTIES or not isinstance(value_node, yaml.MappingNode):
                continue
            # Unity 4 writes each map entry as a repeated `data:` key.
            if any(key.value != "data" for key, _ in value_node.value):
                raise ValueError(f"unexpected legacy material map layout: {key_node.value}")
            result[key_node.value] = [self.construct_object(entry, deep=deep) for _, entry in value_node.value]
        return result


@lru_cache(maxsize=24)
def documents(path):
    chunks = DOCUMENT.split(path.read_text(encoding="utf-8-sig"))
    result = {}
    for i in range(1, len(chunks), 3):
        class_id, local_id = int(chunks[i]), int(chunks[i + 1])
        loader = MaterialLoader if class_id == 21 else yaml.CBaseLoader
        doc, = yaml.load(chunks[i + 2], Loader=loader).values()
        if local_id in result:
            raise ValueError(f"duplicate Unity document ID in {path.name}: {local_id}")
        result[local_id] = (class_id, doc)
    if not result:
        raise ValueError(f"no Unity YAML documents: {path.name}")
    return result


class Project:
    def __init__(self, path, builtin_targets=()):
        self.root = path.resolve(strict=True)
        self.builtin_targets = frozenset(builtin_targets)
        self.files = {p.relative_to(self.root).as_posix(): p for p in self.root.rglob("*") if p.is_file()}
        self.guid_to_paths = defaultdict(list)
        self.path_to_guid = {}
        self.named = defaultdict(list)
        self.scripts = defaultdict(list)
        self.prefabs = defaultdict(list)
        for name, file in self.files.items():
            if name.endswith(".meta"):
                guid, = GUID.findall(file.read_text(encoding="utf-8-sig"))[:1]
                target = name.removesuffix(".meta")
                self.guid_to_paths[guid].append(target)
                self.path_to_guid[target] = guid
            elif name.startswith("Assets/"):
                parts = Path(name).parts
                if ty := SUFFIX_TYPE.get(file.suffix):
                    self.named[(ty, file.stem)].append(name)
                if parts[1] in {"Mesh", "Avatar", "Sprite"} and file.suffix == ".asset":
                    self.named[(parts[1], file.stem)].append(name)
                if file.suffix == ".prefab":
                    self.prefabs[file.stem].append(name)
                if file.suffix == ".cs" and parts[1] in {"Scripts", "Plugins"} and len(parts) >= 4:
                    self.scripts[(parts[2] + ".dll", ".".join(parts[3:-1]), file.stem)].append(name)
        self.missing_meta = sorted(name for name in self.files if name.startswith("Assets/")
                                   and not name.endswith(".meta") and name not in self.path_to_guid)

    def scene(self, name):
        return documents(self.files[name])

    def pointer(self, scene, value):
        if not isinstance(value, dict) or "fileID" not in value:
            return None, None
        local_id = int(value["fileID"])
        if not local_id:
            return "", 0
        if "guid" not in value:
            return scene, local_id
        if container := BUILTIN_CONTAINERS.get(value["guid"]):
            valid = value.get("type") == "0" and (container, local_id) in self.builtin_targets
            return (container if valid else None), local_id
        matches = self.guid_to_paths.get(value["guid"], ())
        return (matches[0] if len(matches) == 1 else None), local_id


def canonical_yaml(project, path, raw):
    text = raw.decode("utf-8-sig")
    if path.endswith(".meta"):
        text = TIME_CREATED.sub("timeCreated: @export-time", text)
    return GUID.sub(
        lambda m: ("guid: @asset:" + project.guid_to_paths[m[1]][0]
                   if len(project.guid_to_paths.get(m[1], ())) == 1 else m[0]),
        text,
    )


def compare_repeat(a, b):
    differences = []
    counts = Counter()
    for path in sorted(a.files.keys() | b.files.keys()):
        if path not in a.files or path not in b.files:
            status = "missing_in_a" if path not in a.files else "missing_in_b"
        else:
            left, right = a.files[path].read_bytes(), b.files[path].read_bytes()
            if left == right:
                status = "identical"
            elif path.endswith(".meta") or (left.startswith(b"%YAML") and right.startswith(b"%YAML")):
                status = ("metadata_only" if canonical_yaml(a, path, left) == canonical_yaml(b, path, right)
                          else "different")
            else:
                status = "different"
        counts[status] += 1
        if status not in {"identical", "metadata_only"}:
            differences.append({"targetPath": path, "status": status})
    return dict(counts), differences


def scene_index(project, phase1):
    scenes = json.loads((phase1 / "scenes.json").read_text())
    settings, = documents(project.files["ProjectSettings/EditorBuildSettings.asset"]).values()
    build = settings[1]["m_Scenes"]
    expected_order = [x["originalPath"] for x in scenes]
    actual_order = [x["path"] for x in build]
    rows = []
    for i, scene in enumerate(scenes):
        entry = build[i] if i < len(build) else {}
        path = scene["originalPath"]
        guid = project.path_to_guid.get(path)
        matches = (entry.get("path") == path and entry.get("enabled") == "1" and guid is not None
                   and ("guid" not in entry or entry["guid"] == guid) and path in project.files)
        rows.append({"buildIndex": scene["buildIndex"], "sourceContainer": scene["sourceFile"],
                     "targetPath": path, "status": "matched" if matches else "mismatch"})
    return rows, actual_order == expected_order and all(row["status"] == "matched" for row in rows)


def source_asset_names(auxiliary, container_names):
    by_casefold = defaultdict(list)
    for name in container_names:
        by_casefold[Path(name).name.casefold()].append(name)
    names = {}
    for file in json.loads(auxiliary.read_text())["Files"]:
        matches = by_casefold.get(Path(file["Name"]).name.casefold(), ())
        if len(matches) == 1:
            for asset in file["Assets"]:
                names[(matches[0], asset["PathID"])] = (asset["Type"], asset["Name"])
    return names


def read_native_names(data, source_objects, names, targets):
    by_container = defaultdict(list)
    for key in targets:
        if key in source_objects and key not in names and source_objects[key][1] in (
            YAML_ASSET_TYPES | {"Shader"}
        ):
            by_container[key[0]].append(key)
    for container, keys in by_container.items():
        _, file = load_file(data, container)
        for key in keys:
            if name := file.objects[key[1]].peek_name():
                names[key] = (source_objects[key][1], name)


def map_objects(project, scene_paths, source_objects, names, scripts):
    mapped = {}
    source_name_counts = Counter(names.values())
    for container, path_id in source_objects:
        key = (container, path_id)
        class_id, ty = source_objects[key]
        if container in scene_paths:
            path = scene_paths[container]
            row = project.scene(path).get(path_id)
            if row and row[0] == class_id:
                mapped[key] = (path, path_id, "scene/class ID/preserved path ID")
                continue
        if ty == "MonoScript":
            candidates = project.scripts.get(scripts.get(key), ())
        else:
            name = names.get(key)
            candidates = project.named.get(name, ()) if source_name_counts[name] == 1 else ()
        if len(candidates) != 1 or candidates[0] not in project.path_to_guid:
            continue
        path = candidates[0]
        local_id = IMPORTED_IDS.get(ty)
        if ty in YAML_ASSET_TYPES:
            ids = [i for i, (cl, _) in documents(project.files[path]).items() if cl == class_id]
            if len(ids) != 1:
                continue
            local_id = ids[0]
        basis = "assembly/namespace/class" if ty == "MonoScript" else "type/unique name"
        if ty == "Shader":
            basis = "source shader name to placeholder (identity only)"
        mapped[key] = (path, local_id, basis)
    return mapped


def map_mesh_payloads(project, data, objects, required, mapped):
    dest_by_payload = defaultdict(list)
    for (ty, _), paths in project.named.items():
        if ty != "Mesh":
            continue
        for path in paths:
            for local_id, (class_id, value) in documents(project.files[path]).items():
                if class_id == 43 and (vertex := value.get("m_VertexData", {}).get("_typelessdata")):
                    key = fingerprint([value["m_VertexData"]["m_VertexCount"],
                                       value["m_IndexBuffer"].lower(), vertex.lower()])
                    dest_by_payload[key].append((path, local_id))
    sources_by_payload = defaultdict(list)
    files = {}
    for key in sorted(required - mapped.keys()):
        if objects[key][1] != "Mesh":
            continue
        container, path_id = key
        if container not in files:
            _, files[container] = load_file(data, container)
        value = files[container].objects[path_id].read_typetree()
        vertex = value["m_VertexData"]
        if vertex["m_DataSize"]:
            signature = fingerprint([str(vertex["m_VertexCount"]), bytes(value["m_IndexBuffer"]).hex(),
                                     bytes(vertex["m_DataSize"]).hex()])
            sources_by_payload[signature].append(key)
    occupied = {(path, local_id) for path, local_id, _ in mapped.values()}
    for signature, sources in sources_by_payload.items():
        candidates = dest_by_payload.get(signature, ())
        if len(sources) == len(candidates) == 1 and candidates[0] not in occupied:
            mapped[sources[0]] = (*candidates[0], "unique vertex/index byte fingerprint")
            occupied.add(candidates[0])


def audit_native_pointers(project, data, db, objects, required, mapped):
    rows = [(c, i, f, t, j) for c, i, f, t, j in db.execute(
        'SELECT container,path_id,field,target,target_id FROM "references" WHERE status = \'resolved\''
    ) if (c, i) in required and NATIVE_EXPORT_POINTERS.fullmatch(f)]

    @lru_cache(maxsize=4)
    def source_file(container):
        return load_file(data, container)[1]

    @lru_cache(maxsize=None)
    def texture_matches(expected, path, local_id):
        if (not path.endswith(".png") or local_id != IMPORTED_IDS["Texture2D"]
                or path + ".meta" not in project.files
                or not re.search(r"^TextureImporter:", project.files[path + ".meta"].read_text(), re.MULTILINE)):
            return False
        source = source_file(expected[0]).objects[expected[1]].read().image.convert("RGBA")
        with Image.open(project.files[path]) as image:
            return source.size == image.size and source.tobytes() == image.convert("RGBA").tobytes()

    def scan():
        anchors = defaultdict(set)
        issues = []
        for container, path_id, field, target, target_id in rows:
            owner = mapped.get((container, path_id))
            if not owner or not owner[0].endswith((".unity", ".prefab", ".mat", ".asset")):
                continue
            owner_path, owner_id, _ = owner
            doc = documents(project.files[owner_path]).get(owner_id)
            if not doc:
                continue
            fields = doc[1]
            if texture := TEXTURE_POINTER.fullmatch(field):
                i = int(texture[1])
                source = source_file(container).objects[path_id].read_typetree()
                name = source["m_SavedProperties"]["m_TexEnvs"][i][0]["name"]
                envs = fields.get("m_SavedProperties", {}).get("m_TexEnvs", ())
                entries = [env["second"] for env in envs if env["first"]["name"] == name]
                value = entries[0].get("m_Texture") if len(entries) == 1 else None
            else:
                head, bracket, index = field.partition("[")
                value = fields.get(head)
                if bracket:
                    i = int(index.rstrip("]"))
                    value = value[i] if isinstance(value, list) and i < len(value) else None
            issue = {"sourceContainer": container, "pathID": path_id, "field": field,
                     "targetContainer": target, "targetPathID": target_id}
            actual_path, local_id = project.pointer(owner_path, value)
            expected = (target, target_id)
            if local_id == 0:
                issues.append({**issue, "status": "nonnull_source_exported_as_null"})
                continue
            if not actual_path:
                issues.append({**issue, "status": "unverified_output_pointer"})
                continue
            if expected in mapped:
                if mapped[expected][:2] != (actual_path, local_id):
                    issues.append({**issue, "status": "different_target_from_identity_map"})
                continue
            class_id, ty = objects[expected]
            if ty == "Texture2D":
                valid = texture_matches(expected, actual_path, local_id)
            elif ty == "Shader":
                valid = actual_path.endswith(".shader") and local_id == IMPORTED_IDS["Shader"]
            elif actual_path.endswith((".unity", ".prefab", ".mat", ".asset")):
                target_doc = documents(project.files[actual_path]).get(local_id)
                valid = target_doc is not None and target_doc[0] == class_id
            else:
                valid = False
            if valid:
                anchors[expected].add((actual_path, local_id))
            else:
                issues.append({**issue, "status": "unexpected_output_type"})
        return anchors, issues

    while True:
        anchors, issues = scan()
        owners = Counter(item for choices in anchors.values() for item in choices)
        occupied = {(path, local_id) for path, local_id, _ in mapped.values()}
        progress = False
        for source, choices in anchors.items():
            if len(choices) != 1:
                continue
            candidate, = choices
            if owners[candidate] == 1 and candidate not in occupied:
                basis = ("material texture slot, TextureImporter and exact RGBA pixels"
                         if objects[source][1] == "Texture2D" else "incoming native pointer and verified target class")
                mapped[source] = (*candidate, basis)
                progress = True
        if not progress:
            return issues


def compare_values(expect, actual, pointer_check, field="", differences=None, schema=None):
    if differences is None:
        differences = []
    schema = schema or {}
    if isinstance(expect, dict) and {"m_FileID", "m_PathID"} <= expect.keys():
        if status := pointer_check(field, expect, actual):
            differences.append({"field": field, "status": status})
    elif isinstance(expect, dict) and isinstance(actual, dict):
        children = {node["name"]: node for node in schema.get("fields", ())}
        for key, value in expect.items():
            name = f"{field}.{key}" if field else key
            if key not in actual:
                differences.append({"field": name, "status": "missing_field"})
            else:
                compare_values(value, actual[key], pointer_check, name, differences, children.get(key))
    elif isinstance(expect, (list, tuple)) and isinstance(actual, list):
        if len(expect) != len(actual):
            differences.append({"field": field, "status": "array_length"})
        for i, (left, right) in enumerate(zip(expect, actual)):
            compare_values(left, right, pointer_check, f"{field}[{i}]", differences, schema.get("element"))
    elif isinstance(expect, list) and isinstance(actual, str) and schema.get("type") == "array":
        fmt = PACKED_TYPES.get(schema["element"]["type"])
        if fmt is None or struct.pack(f"<{len(expect)}{fmt}", *expect).hex() != actual.lower():
            differences.append({"field": field, "status": "packed_array_mismatch"})
    else:
        if isinstance(expect, float) and isinstance(actual, str):
            try:
                number = float(actual.replace(".inf", "inf").replace(".nan", "nan"))
            except ValueError:
                same = False
            else:
                same = math.isclose(expect, number, rel_tol=0, abs_tol=1e-5) or (
                    math.isnan(expect) and math.isnan(number))
                if not same and schema.get("type", "float") == "float":
                    same = struct.pack("<f", expect) == struct.pack("<f", number)
        elif isinstance(expect, bool):
            same = actual in (("1", "true") if expect else ("0", "false"))
        else:
            same = str(expect) == actual
        if not same:
            differences.append({"field": field, "status": "value_mismatch"})
    return differences


def prefab_members(file, container, source_id, project, path, local_id, mapped, script_targets):
    exported = documents(project.files[path])
    members = {}
    reverse = set()
    pending = [(source_id, local_id)]
    while pending:
        original, output = pending.pop()
        if original in members:
            if members[original] != output:
                return None
            continue
        if output in reverse or original not in file.objects or output not in exported:
            return None
        obj = file.objects[original]
        class_id, target = exported[output]
        if obj.class_id != class_id:
            return None
        members[original] = output
        reverse.add(output)
        if class_id not in {1, 4, 114}:
            continue
        value = obj.read_typetree() if class_id != 114 else None
        if class_id == 1:
            if any(compare_values(value[k], target[k], None) for k in ("m_Name", "m_Layer", "m_IsActive")):
                return None
            src = value["m_Component"]
            dst = target["m_Component"]
            if ([str(kind) for kind, _ in src] != [next(iter(component)) for component in dst]
                    or any(pointer["m_FileID"] != 0 for _, pointer in src)):
                return None
            pending.extend((pointer["m_PathID"], int(entry[str(kind)]["fileID"]))
                           for (kind, pointer), entry in zip(src, dst))
        elif class_id == 4:
            if any(compare_values(value[k], target[k], None) for k in ("m_LocalPosition", "m_LocalScale", "m_LocalRotation")):
                return None
            for key in ("m_GameObject", "m_Father", "m_Children"):
                left, right = value[key], target[key]
                if key != "m_Children":
                    left, right = [left], [right]
                if len(left) != len(right):
                    return None
                for src, dst in zip(left, right):
                    a, (target_path, b) = src["m_PathID"], project.pointer(path, dst)
                    if src["m_FileID"] != 0 or bool(a) != bool(b) or (a and target_path != path):
                        return None
                    if a:
                        pending.append((a, b))
        else:
            script = mapped.get(script_targets.get((container, original)))
            if not script or project.pointer(path, target["m_Script"]) != script[:2]:
                return None
            if compare_values(obj.parse_monobehaviour_head().m_Enabled, target["m_Enabled"], None):
                return None
    return members


def map_pilot_assets(project, data, source_objects, targets, mapped, script_targets):
    for container, path_id in sorted(targets - mapped.keys()):
        key = (container, path_id)
        if key in mapped:
            continue
        class_id, ty = source_objects[key]
        if ty not in {"GameObject", "TextAsset", "Material"}:
            continue
        _, file = load_file(data, container)
        value = file.objects[path_id].read_typetree()
        if ty == "GameObject":
            matches = []
            for path in project.prefabs.get(value["m_Name"], ()):
                for local_id, (cl, go) in documents(project.files[path]).items():
                    if cl == class_id and go["m_Name"] == value["m_Name"] and (
                        not compare_values(value["m_IsActive"], go["m_IsActive"], None)
                        and go["m_Layer"] == str(value["m_Layer"])
                        and [str(kind) for kind, _ in value["m_Component"]]
                        == [next(iter(component)) for component in go["m_Component"]]
                    ):
                        matches.append((path, local_id))
            basis = "unique prefab name, GameObject and ordered component types"
        elif ty == "TextAsset":
            raw = value["m_Script"]
            payload = raw.encode("utf-8", "surrogateescape") if isinstance(raw, str) else raw
            matches = [(path, IMPORTED_IDS[ty]) for (kind, _), paths in project.named.items() if kind == ty
                       for path in paths if project.files[path].read_bytes() == payload]
            basis = "unique TextAsset byte payload"
        else:
            matches = [(path, local_id)
                       for (kind, _), paths in project.named.items() if kind == ty for path in paths
                       for local_id, (cl, mat) in documents(project.files[path]).items()
                       if cl == class_id and mat["m_Name"] == value["m_Name"]]
            basis = "unique serialized Material name and class"
        if len(matches) == 1 and matches[0][0] in project.path_to_guid:
            mapped[key] = (*matches[0], basis)
            if ty == "GameObject":
                path, local_id = matches[0]
                members = prefab_members(file, container, path_id, project, path, local_id, mapped, script_targets)
                if members and all((container, source_id) not in mapped
                                   or mapped[(container, source_id)][:2] == (path, target_id)
                                   for source_id, target_id in members.items()):
                    for source_id, target_id in members.items():
                        mapped.setdefault((container, source_id), (path, target_id, "prefab hierarchy/component order"))


def pilot_audit(project, data, db, scene_paths, mapped):
    generator = TypeTreeGenerator("4.7.2f1")
    generator.load_local_dll_folder(str(data / "Managed"))
    counts = Counter()
    differences = []
    for name in PILOT_COUNTS:
        _, file = load_file(data, name)
        required = {path_id for path_id, in db.execute(
            "SELECT path_id FROM objects WHERE container=? AND class_id IN (1,4,114)", (name,))}
        components = {path_id: (assembly, cls, value_hash) for path_id, assembly, cls, value_hash in db.execute(
            "SELECT path_id,assembly,class,value_sha256 FROM components WHERE container=?", (name,))}
        references = {(path_id, field): (target, target_id) for path_id, field, target, target_id in db.execute(
            'SELECT path_id,field,target,target_id FROM "references" WHERE container=?', (name,))}
        path = scene_paths.get(name)
        for path_id in sorted(required):
            obj = file.objects[path_id]
            ty = obj.type.name
            actual = project.scene(path).get(path_id) if path else None
            if not actual or actual[0] != obj.class_id:
                found = [{"field": "", "status": "missing_object"}]
            else:
                schema = None
                if ty == "MonoBehaviour":
                    assembly, cls, value_hash = components[path_id]
                    expect, _, _, fields = read_component(obj, generator, assembly, cls)
                    schema = {"fields": fields}
                    if fingerprint(expect) != value_hash:
                        raise ValueError(f"pilot source differs from G2a: {name}:{path_id}")
                else:
                    expect = obj.read_typetree()
                    if ty == "GameObject":
                        expect = {k: expect[k] for k in ("m_IsActive", "m_Name", "m_Layer", "m_Component")}
                        expect["m_Component"] = [{str(class_id): pointer} for class_id, pointer in expect["m_Component"]]

                def pointer_check(field, original, exported):
                    observed = project.pointer(path, exported)
                    if original["m_PathID"] == 0:
                        return None if observed == ("", 0) else "null_reference_changed"
                    # The legacy GameObject component list records class IDs beside local pointers.
                    if ty == "GameObject" and field.startswith("m_Component["):
                        target = (name, original["m_PathID"])
                    else:
                        target = references.get((path_id, field))
                    if not observed[0]:
                        return "missing_reference"
                    match = mapped.get(target)
                    if not match:
                        return "unverified_reference"
                    return None if observed == match[:2] else "different_reference"

                found = compare_values(expect, actual[1], pointer_check, schema=schema)
            counts[(ty, "matched" if not found else "unresolved")] += 1
            for result in found:
                differences.append({"sourceContainer": name, "pathID": path_id, "class": ty, **result})
    return {f"{ty}:{status}": count for (ty, status), count in counts.items()}, differences


def resource_keys(project, data, db, objects, mapped):
    source, = db.execute("SELECT container,path_id FROM objects WHERE type='ResourceManager'").fetchall()
    _, file = load_file(data, source[0])
    assets = file.objects[source[1]].read_typetree()["m_Container"]
    container_names = defaultdict(list)
    ids = defaultdict(set)
    for container, path_id in objects:
        ids[container].add(path_id)
        if not container_names[container]:
            container_names[container].append(container)
            basename = Path(container).name
            if basename != container:
                container_names[basename].append(container)
    paths = defaultdict(list)
    for path in project.files:
        if path.startswith("Assets/Resources/") and not path.endswith(".meta"):
            key = Path(path.removeprefix("Assets/Resources/")).with_suffix("").as_posix()
            paths[key.casefold()].append((key, path))
    externals = [ref.path for ref in file.externals]
    rows = []
    matched_paths = set()
    for key, pointer in assets:
        path_id = pointer["m_PathID"]
        container, status = resolve(pointer["m_FileID"], path_id, source[0], externals, container_names, ids)
        candidates = paths.get(key.casefold(), ())
        target_type = objects[(container, path_id)][1] if status == "resolved" else None
        path = None
        duplicate_ids = []
        if status != "resolved":
            result = "unresolved_source_pointer"
        elif not candidates:
            result = "missing_key"
        elif len(candidates) != 1:
            result = "ambiguous_key"
        else:
            target_key, path = candidates[0]
            matched_paths.add(path)
            result = "exact" if target_key == key else "case_changed"
            if (target_type in IMPORTED_IDS and SUFFIX_TYPE.get(Path(path).suffix) == target_type
                    and path in project.path_to_guid):
                asset_key = (container, path_id)
                if asset_key not in mapped:
                    mapped[asset_key] = (path, IMPORTED_IDS[target_type], "ResourceManager key and imported type")
                elif mapped[asset_key][:2] != (path, IMPORTED_IDS[target_type]):
                    result = "conflicting_asset_mapping"
            elif ((target_type, Path(path).suffix) in {("GameObject", ".prefab"), ("MonoBehaviour", ".asset")}
                  and path in project.path_to_guid):
                # This checks the static Resources path without claiming the prefab imports.
                headers = list(DOCUMENT.finditer(project.files[path].read_text(encoding="utf-8-sig")))
                classes = {int(header[1]) for header in headers}
                if objects[(container, path_id)][0] not in classes or (target_type == "GameObject" and 1001 not in classes):
                    result = "unexpected_native_resource_class"
                duplicate_ids = sorted(i for i, count in Counter(int(header[2]) for header in headers).items()
                                       if count > 1)
            else:
                result = "unexpected_asset_type_or_missing_meta"
        row = {"key": key, "sourceContainer": container, "pathID": path_id, "class": target_type,
               "targetPath": path, "status": result}
        if duplicate_ids:
            row["duplicateNativeDocumentIDs"] = duplicate_ids
        rows.append(row)
    extras = sorted(path for matches in paths.values() for _, path in matches if path not in matched_paths)
    for row in rows:
        if row["status"] == "missing_key":
            trimmed = "/".join(part.strip() for part in row["key"].split("/")).casefold()
            variants = [path for path in extras
                        if Path(path.removeprefix("Assets/Resources/")).with_suffix("").as_posix().casefold() == trimmed]
            if len(variants) == 1:
                row["candidateTrimmedPath"] = variants[0]
                if row["class"] == "AudioClip":
                    stream = db.execute("SELECT resource,offset,size FROM streams WHERE container=? AND path_id=? "
                                        "AND status='readable'", (row["sourceContainer"], row["pathID"])).fetchone()
                    if stream:
                        resource, offset, size = stream
                        with (data / resource).open("rb") as file:
                            file.seek(offset)
                            exact_payload = file.read(size) == project.files[variants[0]].read_bytes()
                        row["candidatePayloadMatches"] = exact_payload
                        if exact_payload:
                            mapped[(row["sourceContainer"], row["pathID"])] = (
                                variants[0], IMPORTED_IDS["AudioClip"], "trimmed ResourceManager key and exact stream bytes")
    return rows, extras


def reachable_objects(db):
    adjacency = defaultdict(set)
    for src, path_id, target, target_id in db.execute(
        'SELECT container,path_id,target,target_id FROM "references" WHERE status = \'resolved\''
    ):
        adjacency[(src, path_id)].add((target, target_id))
    roots = {(name, path_id) for name, path_id in db.execute("SELECT container,path_id FROM objects WHERE class_id=1")
             if name in PILOT_COUNTS}
    seen = set(roots)
    pending = list(roots)
    while pending:
        children = adjacency[pending.pop()] - seen
        seen.update(children)
        pending.extend(children)
    return seen


def inspect_resources(project, source_objects, mapped, resource_rows, extras):
    audio_formats = Counter()
    sample_groups = defaultdict(list)
    for name, path in project.files.items():
        if path.suffix not in {".wav", ".mp3"}:
            continue
        with path.open("rb") as file:
            head = file.read(12)
        if path.suffix == ".wav":
            audio_formats["wav" if head[:4] == b"RIFF" and head[8:] == b"WAVE" else "invalid_wav"] += 1
        else:
            valid = head.startswith(b"ID3") or len(head) >= 2 and head[0] == 255 and head[1] & 224 == 224
            audio_formats["mp3" if valid else "invalid_mp3"] += 1
        sample_groups[(name.split("/")[1], path.suffix)].append(path)
    samples = Counter()
    for group in sample_groups.values():
        group.sort()
        for i in sorted({0, len(group) // 4, len(group) // 2, len(group) * 3 // 4, len(group) - 1}):
            probe = subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                 "stream=codec_name", "-of", "csv=p=0", str(group[i])],
                capture_output=True, text=True, timeout=15,
            )
            samples[probe.stdout.strip() if probe.returncode == 0 and probe.stdout.strip() else "unreadable"] += 1
    scripts = [p for p in project.files.values() if p.suffix == ".cs"]
    apis = re.compile(r"\b(Resources\s*\.\s*Load(?:All)?|Application\s*\.\s*LoadLevel(?:Async)?"
                      r"|AssetBundle\s*\.\s*CreateFromMemory|StreamingAssets|System\.Reflection)\b")
    dynamic_sites = Counter(api.replace(" ", "") for path in scripts
                            for api in apis.findall(path.read_text(encoding="utf-8-sig")))
    audio_sources = [key for key, (_, ty) in source_objects.items() if ty == "AudioClip"]
    return {
        "audio": {"source": len(audio_sources), "mapped": sum(key in mapped for key in audio_sources),
                  "exported_headers": dict(audio_formats), "ffprobe_samples": dict(samples),
                  "decoded": "not exhaustively checked"},
        "code": {"cs": len(scripts), "dll": sum(p.suffix == ".dll" for p in project.files.values()),
                 "stub_markers": sum("NotImplementedException" in p.read_text(encoding="utf-8-sig") for p in scripts),
                 "status": "recovered source/DLL candidates; compilation and method parity unverified"},
        "shaders": {"source": sum(ty == "Shader" for _, ty in source_objects.values()),
                    "placeholder": sum(p.suffix == ".shader" for p in project.files.values()), "mode": "Dummy"},
        "dynamic_resources": {
            "source_keys": len(resource_rows), "key_status": dict(Counter(r["status"] for r in resource_rows)),
            "extra_exported_paths": len(extras),
            "native_files_with_duplicate_document_ids": sum("duplicateNativeDocumentIDs" in row for row in resource_rows),
            "observed_source_api_occurrences": dict(dynamic_sites), "status": "runtime keys unverified"},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("data", "phase1", "index", "run-a", "run-b", "out"):
        parser.add_argument("--" + arg, required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(mode=0o700)
    summaries = []
    with closing(sqlite3.connect(args.index.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        objects = {(name, path_id): (id_, ty) for name, path_id, id_, ty in db.execute(
            "SELECT container,path_id,class_id,type FROM objects ORDER BY container,path_id")}
        builtins = {key for key in objects if key[0] in BUILTIN_GUIDS}
        a, b = [Project(project_root(run / "raw"), builtins) for run in (args.run_a, args.run_b)]
        scene_rows, scene_order = scene_index(a, args.phase1)
        _, repeat_order = scene_index(b, args.phase1)
        scene_paths = {row["sourceContainer"]: row["targetPath"] for row in scene_rows if row["status"] == "matched"}
        script_rows = db.execute("SELECT container,path_id FROM objects WHERE type='MonoScript'")
        scripts = {}
        script_files = {}
        for container, path_id in script_rows:
            if container not in script_files:
                _, script_files[container] = load_file(args.data, container)
            value = script_files[container].objects[path_id].read_typetree()
            scripts[(container, path_id)] = (value["m_AssemblyName"], value["m_Namespace"], value["m_ClassName"])
        targets = set(db.execute("SELECT target,target_id FROM \"references\" WHERE expected_type IS NOT NULL "
                                 "AND status='resolved'"))
        script_targets = {(name, path_id): (target, target_id) for name, path_id, target, target_id in db.execute(
            "SELECT container,path_id,target,target_id FROM \"references\" WHERE field='m_Script' AND status='resolved'"
        )}
        required = reachable_objects(db)
        for project, run, label in ((a, args.run_a, "a"), (b, args.run_b, "b")):
            names = source_asset_names(run / "raw/AuxiliaryFiles/path_id_map.json", {name for name, _ in objects})
            read_native_names(args.data, objects, names, targets | required)
            mapped = map_objects(project, scene_paths, objects, names, scripts)
            mapped.update({key: (*key, "pinned engine collection redirect and original path ID")
                           for key in builtins & required})
            map_pilot_assets(project, args.data, objects, targets, mapped, script_targets)
            map_mesh_payloads(project, args.data, objects, required, mapped)
            keys, extras = resource_keys(project, args.data, db, objects, mapped)
            native_issues = audit_native_pointers(project, args.data, db, objects, required, mapped)
            counts, issues = pilot_audit(project, args.data, db, scene_paths, mapped)
            jsonl(args.out / f"pilot-issues-{label}.jsonl", issues)
            jsonl(args.out / f"native-pointer-issues-{label}.jsonl", native_issues)
            if label == "a":
                resources = inspect_resources(a, objects, mapped, keys, extras)
                jsonl(args.out / "resource-keys.jsonl", keys)
                jsonl(args.out / "export-map.jsonl", ({
                    "sourceContainer": key[0], "pathID": key[1], "class": ty,
                    "targetPath": match[0] if match else None,
                    "guid": (BUILTIN_GUIDS.get(match[0]) or a.path_to_guid.get(match[0])) if match else None,
                    "localFileID": match[1] if match else None, "matchBasis": match[2] if match else None,
                    "reachableFromPilotSceneObjects": key in required,
                    "status": "mapped" if match else "unverified",
                } for key, (_, ty) in objects.items() for match in [mapped.get(key)]))
            unmapped = required - mapped.keys()
            destinations = Counter((path, id_) for path, id_, _ in mapped.values())
            summaries.append({"mapped": len(mapped), "pilot": counts,
                              "pilot_issue_counts": dict(Counter(row["status"] for row in issues)),
                              "native_pointer_issue_counts": dict(Counter(row["status"] for row in native_issues)),
                              "reachable_objects": len(required), "reachable_mapped": len(required) - len(unmapped),
                              "reachable_unmapped_by_type": dict(Counter(objects[key][1] for key in sorted(unmapped))),
                              "resources_exact": bool(keys) and not extras and all(row["status"] == "exact" for row in keys),
                              "many_to_one_targets": sum(count > 1 for count in destinations.values()),
                              "missing_meta": dict(Counter(Path(p).suffix for p in project.missing_meta)),
                              "duplicate_guids": sum(len(paths) > 1 for paths in project.guid_to_paths.values())})
    repeat, diffs = compare_repeat(a, b)
    jsonl(args.out / "repeat-differences.jsonl", diffs)
    jsonl(args.out / "scenes.jsonl", scene_rows)
    for run in (args.run_a, args.run_b):
        log = (run / "AssetRipper.log").read_text()
        if "Finished post-export" not in log or "ShaderExportMode: Dummy" not in log:
            raise ValueError("expected completed export with the pinned default shader mode")
    checks = {
        "all_51_scenes": len(scene_rows) == 51 and scene_order and repeat_order,
        "required_pilot_assets": all(not run["pilot_issue_counts"] and not run["reachable_unmapped_by_type"]
                                    and not run["native_pointer_issue_counts"]
                                    and run["duplicate_guids"] == 0 and run["many_to_one_targets"] == 0
                                    for run in summaries),
        "resource_paths_preserved": all(run["resources_exact"] for run in summaries),
        "repeat_export_equivalent": not diffs,
    }
    result = {"scenes": len(scene_rows), "scene_order": scene_order and repeat_order, "checks": checks,
              "run_a": summaries[0], "run_b": summaries[1], "repeat": repeat, "resources": resources,
              "g2b": "PASS" if all(checks.values()) else "NOT_PASSED"}
    (args.out / "g2b.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"G2b: {result['g2b']}; audited {len(scene_rows)} scenes and {len(a.files)} exported files; see {args.out}")
    return int(result["g2b"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
