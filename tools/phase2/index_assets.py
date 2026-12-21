"""Index a verified Phase 1 staging tree without exporting game content."""

import argparse
from collections import Counter
from contextlib import closing
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sqlite3
import subprocess

import UnityPy
from UnityPy.exceptions import TypeTreeError
from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator
from UnityPy.streams import EndianBinaryReader

from pilot_fields import HEADER, fingerprint, first_difference, read_component


DATA = "assets/bin/Data/"
REGISTRY = "sharedassets0.assets"
PILOT_COUNTS = {"mainData": 8, "level0": 12, "level1": 69, "level5": 65, "level6": 214}
DECODE_ERRORS = (ValueError, EOFError, TypeTreeError, RuntimeError)


def section(name):
    if re.fullmatch(r"[a-f0-9]{32}", name):
        return "hex"
    if re.fullmatch(r"sharedassets(?:[1-9]\d*)\.assets", name):
        return "shared"
    if name == "mainData" or re.fullmatch(r"level\d+", name):
        return "scene"
    return "support"


def load_file(data, name):
    env = UnityPy.load(str(data / name))
    file, = env.files.values()
    return env, file


def target_name(raw, names):
    path = raw.replace("\\", "/").removeprefix("archive:/").lstrip("/")
    matches = names.get(path, names.get(PurePosixPath(path).name, ()))
    return matches[0] if len(matches) == 1 else None


def resolve(file_id, path_id, owner, externals, names, ids):
    if not path_id:
        return None, "null"
    if file_id == 0:
        target = owner
    elif 1 <= file_id <= len(externals):
        target = target_name(externals[file_id - 1], names)
        if target is None:
            return None, "unresolved_external"
    else:
        return None, "invalid_file_id"
    return target, "resolved" if path_id in ids.get(target, ()) else "missing_object"


def walk(value, field=""):
    if isinstance(value, dict):
        if {"m_FileID", "m_PathID"} <= value.keys():
            yield "pointer", field, (value["m_FileID"], value["m_PathID"])
        elif {"offset", "size", "path"} <= value.keys():
            yield "stream", field, (value["path"], value["offset"], value["size"])
        elif {"m_Offset", "m_Size", "m_Source"} <= value.keys():
            yield "stream", field, (value["m_Source"], value["m_Offset"], value["m_Size"])
        else:
            for key, child in value.items():
                yield from walk(child, f"{field}.{key}" if field else key)
    elif isinstance(value, (tuple, list)):
        for i, child in enumerate(value):
            yield from walk(child, f"{field}[{i}]")


def stream_status(data, streams, name, offset, size):
    if not name and size == 0:
        return None, "empty"
    if name not in streams:
        return None, "missing_stream"
    length = streams[name]
    if offset < 0 or size < 0 or offset + size > length:
        return length, "outside_stream"
    with (data / name).open("rb") as file:
        file.seek(offset)
        left = size
        while left:
            chunk = file.read(min(left, 1024 * 1024))
            if not chunk:
                return length, "short_read"
            left -= len(chunk)
    return length, "readable"


def legacy_audio(obj, name):
    # Unity 4 stores the size and offset after the aligned legacy AudioClip header
    # when the data is in the container's own sidecar rather than inline.
    reader = EndianBinaryReader(obj.get_raw_data(), endian=obj.reader.endian)
    reader.read_aligned_string()
    reader.read_int()  # format
    reader.read_int()  # audio type
    reader.read_boolean()
    reader.read_boolean()
    reader.align_stream()
    reader.read_int()  # stream mode
    size = reader.read_int()
    remaining = obj.byte_size - reader.Position
    if size >= 0 and remaining == ((size + 3) & ~3):
        return "inline", (None, None, size)
    if size > 0 and remaining == 4:
        return "stream", (name + ".resS", reader.read_u_int(), size)
    raise ValueError(f"unrecognized legacy AudioClip layout: size={size}, remaining={remaining}")


def managed_types(data, previous, report, assemblies):
    types = {}
    evidence = {}
    for assembly in sorted(assemblies):
        if not (data / "Managed" / assembly).is_file():
            continue
        evidence_name = f"{Path(assembly).stem}-members.json"
        path = previous / evidence_name
        if not path.is_file():
            text = subprocess.check_output(
                ["rea", "inspect-managed-members", str(data / "Managed" / assembly), "--json"],
                timeout=60, text=True,
            )
            path = report / evidence_name
            path.write_text(text, encoding="utf-8")
        record = json.loads(path.read_text(encoding="utf-8"))
        result = record["normalized_result"]
        with (data / "Managed" / assembly).open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != result["artifact"]["sha256"]:
                raise ValueError(f"REA evidence does not match staged assembly: {assembly}")
        if result["coverage"]["state"] != "complete":
            raise ValueError(f"incomplete REA type metadata: {assembly}")
        types[assembly] = {row["full_name"]: row for row in result["types"]}
        evidence[assembly] = record["evidence_id"]
    return types, evidence


SCHEMA = """
CREATE TABLE containers(name TEXT PRIMARY KEY, category TEXT, bytes INTEGER, externals TEXT);
CREATE TABLE objects(container TEXT, path_id INTEGER, class_id INTEGER, type TEXT, offset INTEGER,
                     bytes INTEGER, PRIMARY KEY (container, path_id));
CREATE TABLE components(container TEXT, path_id INTEGER, assembly TEXT, class TEXT,
                        script_status TEXT, field_status TEXT, fields TEXT, detail TEXT,
                        value_sha256 TEXT, schema_sha256 TEXT, semantic_status TEXT,
                        PRIMARY KEY (container, path_id));
CREATE TABLE pilot_schemas(sha256 TEXT, assembly TEXT, class TEXT, source TEXT,
                           inheritance TEXT, fields TEXT, PRIMARY KEY (sha256, assembly, class));
CREATE TABLE "references"(container TEXT, path_id INTEGER, field TEXT, file_id INTEGER,
                          target_id INTEGER, target TEXT, status TEXT,
                          expected_type TEXT, target_type TEXT);
CREATE TABLE streams(container TEXT, path_id INTEGER, field TEXT, resource TEXT,
                     offset INTEGER, size INTEGER, file_size INTEGER, status TEXT);
CREATE TABLE issues(container TEXT, path_id INTEGER, scope TEXT, error TEXT);
"""


def managed_inheritance(types, cls):
    by_token = {row["token"]: row for row in types.values()}
    row = types[cls]
    chain = []
    while row:
        token = row["extends_token"]
        chain.append({"type": row["full_name"], "token": row["token"], "extends_token": token})
        row = by_token.get(token)
    return chain


def oracle_difference(values, oracle):
    if not isinstance(oracle, dict) or not isinstance(oracle.get("m_Structure"), dict):
        return "missing AssetRipper MonoBehaviour structure"
    if any(field not in oracle for field in HEADER):
        return "missing AssetRipper MonoBehaviour header field"
    if set(oracle["m_Structure"]) & set(HEADER):
        return "custom field collides with AssetRipper MonoBehaviour header"
    return first_difference(values, {**{field: oracle[field] for field in HEADER}, **oracle["m_Structure"]})


def index(data, phase1, report, db, oracle):
    inventory = json.loads((phase1 / "inventory.json").read_text())
    paths = {r["logicalContainer"].removeprefix(DATA) for r in inventory
             if r["kind"] in {"split", "serialized"}}
    streams = {r["relativePath"].removeprefix(DATA): r["bytes"] for r in inventory
               if r["kind"] == "resourceStream"}
    expected = json.loads((phase1 / "input.json").read_text())["logicalContainers"]
    if len(paths) != expected or sum(section(n) == "hex" for n in paths) != 7015:
        raise ValueError("Phase 1 logical container count mismatch")
    for path, length in streams.items():
        if (data / path).stat().st_size != length:
            raise ValueError(f"stream size differs from Phase 1 inventory: {path}")
    builtins = {"Resources/unity_builtin_extra", "unity default resources"}
    paths |= builtins
    names = {path: (path,) for path in paths}
    for path in builtins:
        names[PurePosixPath(path).name] = (path,)
    _, registry_file = load_file(data, REGISTRY)
    registry = {}
    for obj in registry_file.objects.values():
        if obj.type.name == "MonoScript":
            value = obj.read_typetree()
            registry[obj.path_id] = (value["m_AssemblyName"], ".".join(
                filter(None, (value["m_Namespace"], value["m_ClassName"]))))
    types, evidence = managed_types(data, phase1 / "rea", report, {a for a, _ in registry.values()})
    ids, externals = {}, {}
    for name in sorted(paths):
        try:
            _, file = load_file(data, name)
        except DECODE_ERRORS as error:
            db.execute("INSERT INTO issues VALUES (?,NULL,'container',?)", (name, str(error)))
            continue
        length = (data / name).stat().st_size
        external = [ref.path for ref in file.externals]
        externals[name] = external
        ids[name] = set(file.objects)
        db.execute("INSERT INTO containers VALUES (?,?,?,?)", (name, section(name), length, json.dumps(external)))
        for obj in file.objects.values():
            if not 0 <= obj.byte_start <= obj.byte_start + obj.byte_size <= length:
                raise ValueError(f"object extends beyond {name}: {obj.path_id}")
        db.executemany("INSERT INTO objects VALUES (?,?,?,?,?,?)", (
            (name, o.path_id, o.class_id, o.type.name, o.byte_start, o.byte_size) for o in file.objects.values()
        ))

    generator = TypeTreeGenerator("4.7.2f1")
    generator.load_local_dll_folder(str(data / "Managed"))
    pilot_dependencies = PILOT_COUNTS.keys() & ids.keys()
    pending = list(pilot_dependencies)
    while pending:
        name = pending.pop()
        for raw in externals[name]:
            target = target_name(raw, names)
            if target in ids and target not in pilot_dependencies:
                pilot_dependencies.add(target)
                pending.append(target)
    coverage = Counter()
    schemas = set()
    for name in sorted(ids):
        _, file = load_file(data, name)
        for obj in file.objects.values():
            key = (name, obj.path_id)

            def reference(field, pointer, expected_type=None):
                dst, status = resolve(*pointer, name, externals[name], names, ids)
                db.execute('INSERT INTO "references" VALUES (?,?,?,?,?,?,?,?,NULL)',
                           (*key, field, *pointer, dst, status, expected_type))
                return dst, status

            def stream(field, value):
                raw, offset, size = value
                resource = PurePosixPath(raw.replace("\\", "/")).name if raw else ""
                file_size, status = stream_status(data, streams, resource, offset, size)
                db.execute("INSERT INTO streams VALUES (?,?,?,?,?,?,?,?)",
                           (*key, field, resource, offset, size, file_size, status))

            try:
                if obj.type.name == "MonoBehaviour":
                    head = obj.parse_monobehaviour_head()
                    script = head.m_Script
                    pilot = name in PILOT_COUNTS
                    reference("m_GameObject", (head.m_GameObject.m_FileID, head.m_GameObject.m_PathID),
                              "GameObject" if pilot else None)
                    destination, status = reference("m_Script", (script.m_FileID, script.m_PathID),
                                                    "MonoScript" if pilot else None)
                    identity = registry.get(script.m_PathID) if destination == REGISTRY and status == "resolved" else None
                    assembly, cls = identity or (None, None)
                    status = ("matched" if cls in types.get(assembly, ()) else "unmatched") if identity else (
                        "not_in_registry" if status == "resolved" else status)
                    field_status, fields, detail = "untested", [], None
                    value_hash, schema_hash, semantic_status = None, None, "unchecked"
                    if pilot:
                        try:
                            if status != "matched":
                                raise ValueError(f"unmatched pilot script: {status}")
                            value, pointer_types, source, schema = read_component(obj, generator, assembly, cls)
                            for field in ("m_GameObject", "m_Script"):
                                ptr = getattr(head, field)
                                if value[field] != {"m_FileID": ptr.m_FileID, "m_PathID": ptr.m_PathID}:
                                    raise ValueError(f"{field} differs from engine header")
                        except DECODE_ERRORS as error:
                            field_status, detail = "failed", f"{type(error).__name__}: {error}"
                        else:
                            custom = {field: val for field, val in value.items() if field not in HEADER}
                            fields = list(custom)
                            field_status = "byte_read" if fields else "no_custom_fields"
                            value_hash = fingerprint(value)
                            schema_hash = fingerprint(schema)
                            schema_key = schema_hash, assembly, cls
                            if schema_key not in schemas:
                                chain = managed_inheritance(types[assembly], cls)
                                db.execute("INSERT INTO pilot_schemas VALUES (?,?,?,?,?,?)",
                                           (*schema_key, source, json.dumps(chain), json.dumps(schema)))
                                schemas.add(schema_key)
                            if oracle is not None:
                                oracle_obj = oracle.get(name, {}).get(str(obj.path_id))
                                detail = oracle_difference(value, oracle_obj)
                                semantic_status = "matched" if detail is None else "mismatch"
                            for kind, field, pointer in walk(custom):
                                if kind == "pointer":
                                    reference(field, pointer, pointer_types[field])
                                else:
                                    stream(field, pointer)
                    db.execute("INSERT INTO components VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                               (*key, assembly, cls, status, field_status, json.dumps(fields), detail,
                                value_hash, schema_hash, semantic_status))
                    coverage[f"{section(name)}:{status}"] += 1
                elif obj.type.name == "AudioClip":
                    mode, value = legacy_audio(obj, name)
                    if mode == "stream":
                        stream("legacy AudioClip", value)
                    else:
                        db.execute("INSERT INTO streams VALUES (?,?,?,NULL,NULL,?,NULL,'inline')",
                                   (*key, "legacy AudioClip", value[2]))
                elif name in pilot_dependencies or obj.type.name == "Texture2D":
                    for kind, field, value in walk(obj.read_typetree()):
                        (reference if kind == "pointer" else stream)(field, value)
            except DECODE_ERRORS as error:
                db.execute("INSERT INTO issues VALUES (?,?,?,?)",
                           (*key, obj.type.name, f"{type(error).__name__}: {error}"))
    db.execute("""
        UPDATE "references" AS r
        SET target_type = (
            SELECT CASE WHEN o.type = 'MonoBehaviour' AND r.expected_type != 'MonoBehaviour'
                        THEN coalesce(c.class, o.type) ELSE o.type END
            FROM objects AS o
            LEFT JOIN components AS c USING (container, path_id)
            WHERE o.container = r.target AND o.path_id = r.target_id
        )
        WHERE r.expected_type IS NOT NULL AND r.status = 'resolved'
    """)
    db.execute("""
        UPDATE "references" SET status = 'unexpected_type'
        WHERE expected_type IS NOT NULL AND status = 'resolved' AND target_type IS NOT expected_type
    """)
    db.commit()
    return {"containers_expected": expected, "containers_indexed": len(ids.keys() - builtins),
            "hex_expected": 7015,
            "registry_records": len(registry), "rea_evidence": evidence,
            "component_identities": dict(coverage), "pilot_external_closure": len(pilot_dependencies),
            "stream_files": len(streams)}


def report_results(db, report, summary):
    for table in ("containers", "objects", "components", "pilot_schemas", "references", "streams", "issues"):
        cursor = db.execute(f'SELECT * FROM "{table}"')
        summary[table] = db.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
        with (report / f"{table}.jsonl").open("x", encoding="utf-8") as file:
            for row in cursor:
                result = dict(row)
                for key in ("fields", "externals", "inheritance"):
                    if key in result:
                        result[key] = json.loads(result[key])
                file.write(json.dumps(result, ensure_ascii=False) + "\n")
    for name, query in {
        "container_groups": "SELECT category,count(*) FROM containers GROUP BY category",
        "hex_object_types": "SELECT type,count(*) FROM objects JOIN containers ON name=container WHERE category='hex' GROUP BY type",
        "stream_status": "SELECT status,count(*) FROM streams GROUP BY status",
        "reference_status": 'SELECT status,count(*) FROM "references" GROUP BY status',
        "typed_pilot_references": 'SELECT status,count(*) FROM "references" '
                                  'WHERE expected_type IS NOT NULL GROUP BY status',
        "pilot_fields": "SELECT field_status,count(*) FROM components WHERE field_status != 'untested' "
                        "GROUP BY field_status",
        "pilot_semantics": "SELECT semantic_status,count(*) FROM components WHERE field_status != 'untested' "
                           "GROUP BY semantic_status",
    }.items():
        summary[name] = dict(db.execute(query))
    summary["stream_files_referenced"] = db.execute(
        "SELECT count(DISTINCT resource) FROM streams WHERE status='readable'").fetchone()[0]
    summary["component_coverage"] = {
        group: dict(zip(("total", "identityMatched", "fullRead", "noCustomFields", "failed", "untested"), counts))
        for group, *counts in db.execute("""
            SELECT category, count(*), sum(script_status = 'matched'),
                   sum(field_status IN ('byte_read', 'no_custom_fields')),
                   sum(field_status = 'no_custom_fields'), sum(field_status = 'failed'),
                   sum(field_status = 'untested')
            FROM components JOIN containers ON name = container GROUP BY category
        """)
    }


def check_g2a(db, summary, oracle):
    pilot_keys = {(name, path_id) for name, path_id in db.execute(
        "SELECT container, path_id FROM components WHERE field_status != 'untested'"
    )}
    counts = dict(Counter(name for name, _ in pilot_keys))
    expected_references = {"resolved", "null"}
    null_required = db.execute("""
        SELECT count(*) FROM "references" WHERE expected_type IS NOT NULL AND status = 'null'
        AND field IN ('m_GameObject', 'm_Script')
    """).fetchone()[0]
    identities = summary["component_identities"]
    pilot_structure = (
        counts == PILOT_COUNTS
        and summary["pilot_schemas"] == 50
        and summary["pilot_fields"].get("failed", 0) == 0
    )
    checks = {
        "inventory": (summary["containers_indexed"] == summary["containers_expected"]
                      and summary["container_groups"].get("hex") == summary["hex_expected"]
                      and identities.get("scene:matched") == 7938 and identities.get("shared:matched") == 907
                      and summary["issues"] == 0),
        "pilot_structure": pilot_structure,
        "pilot_semantics": (
            summary["pilot_semantics"] == {"matched": sum(PILOT_COUNTS.values())}
            and {(name, path_id) for name, rows in oracle.items() for path_id in rows}
            == {(name, str(path_id)) for name, path_id in pilot_keys}
        ) if oracle is not None else None,
        "references_and_streams": (
            set(summary["reference_status"]) <= expected_references
            and set(summary["typed_pilot_references"]) <= expected_references
            and summary["typed_pilot_references"].get("resolved", 0) > 0
            and null_required == 0
            and set(summary["stream_status"]) <= {"inline", "readable", "empty"}
            and summary["stream_files_referenced"] == summary["stream_files"]
        ),
    }
    summary["pilot_scene_counts"] = counts
    summary["g2a_checks"] = checks
    summary["g2a"] = "FAIL" if False in checks.values() else "UNVERIFIED" if None in checks.values() else "PASS"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--phase1", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="new, private report directory")
    parser.add_argument("--oracle-json", type=Path, help="private AssetRipper JSON by scene and path ID")
    args = parser.parse_args()
    oracle = None
    if args.oracle_json:
        raw_oracle = args.oracle_json.read_bytes()
        oracle = json.loads(raw_oracle)
        if not isinstance(oracle, dict) or any(not isinstance(rows, dict) for rows in oracle.values()):
            raise ValueError("oracle must map scene names to objects keyed by path ID")
    args.out.mkdir(mode=0o700)
    with closing(sqlite3.connect(args.out / "asset-index.sqlite")) as db:
        db.row_factory = sqlite3.Row
        db.executescript(SCHEMA)
        summary = index(args.data.resolve(), args.phase1, args.out, db, oracle)
        report_results(db, args.out, summary)
        check_g2a(db, summary, oracle)
    if oracle is not None:
        summary["oracle_sha256"] = hashlib.sha256(raw_oracle).hexdigest()
    (args.out / "recovery.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Indexed {summary['containers']} containers and {summary['objects']} objects; G2a {summary['g2a']}; see {args.out}")
    return int(summary["g2a"] == "FAIL")


if __name__ == "__main__":
    raise SystemExit(main())
