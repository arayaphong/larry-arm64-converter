import struct
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from UnityPy.files.ObjectReader import get_typetree_node
from UnityPy.helpers.UnityVersion import UnityVersion

from audit_export import BUILTIN_GUIDS, Project, canonical_yaml, compare_values, documents
from index_assets import legacy_audio, oracle_difference, resolve, stream_status
from pilot_fields import read_component, read_fields
from repair_export import REDIRECT, flow_pointer, patch_material_slots, resource_copy_plan


def node(name, kind, *children, align=False):
    return SimpleNamespace(m_Name=name, m_Type=kind, m_Children=children, m_MetaFlag=0x4000 if align else 0)


class PilotFieldTests(unittest.TestCase):
    def test_reads_real_header_before_string_array_and_following_pointer(self):
        labels = node("labels", "string", node("Array", "Array", node("size", "int"), node("data", "string")))
        target = node("target", "PPtr<$GameObject>", node("m_FileID", "int"), node("m_PathID", "int"))
        version = UnityVersion.from_str("4.7.2f1")
        base = get_typetree_node(114, version).m_Children
        # The generated header knows the field names but omits padding after m_Enabled.
        bad_header = [node(field.m_Name, field.m_Type, *field.m_Children) for field in base]
        generator = SimpleNamespace(get_nodes_up=lambda *_: node("Base", "Test", *bad_header, labels, target))
        payload = struct.pack("<iiB3xiii", 0, 7, 1, 2, 9, 0)
        payload += struct.pack("<ii4si4sii", 2, 3, b"one", 3, b"two", 4, 8)
        obj = SimpleNamespace(version=version, class_id=114, serialized_type=None,
                              get_raw_data=lambda: payload, reader=SimpleNamespace(endian="<"))

        values, pointers, _, _ = read_component(obj, generator, "Test.dll", "Test")
        self.assertEqual(values["m_Script"], {"m_FileID": 2, "m_PathID": 9})
        self.assertEqual(values["labels"], ["one", "two"])
        self.assertEqual(values["target"], {"m_FileID": 4, "m_PathID": 8})
        self.assertEqual(pointers["target"], "GameObject")

    def test_rejects_bad_nested_counts_and_padding(self):
        label = node("label", "string")
        labels = node("labels", "string", node("Array", "Array", node("size", "int"), label))
        with self.assertRaisesRegex(ValueError, r"labels\[0\] at 4/8: invalid string length"):
            read_fields(struct.pack("<ii", 1, -3), "<", [labels])
        with self.assertRaisesRegex(ValueError, r"labels at 0/4: invalid array length"):
            read_fields(struct.pack("<i", 1_000_000), "<", [labels])
        with self.assertRaisesRegex(ValueError, r"label at 0/5: attempted to read through 8"):
            read_fields(struct.pack("<i", 1) + b"x", "<", [label])

    def test_reports_oracle_array_mismatch_without_exposing_values(self):
        header = {"m_GameObject": {}, "m_Enabled": 1, "m_Script": {}, "m_Name": ""}
        first = {**header, "labels": ["a", "b"]}
        self.assertIsNone(oracle_difference(first, {**header, "m_Structure": {"labels": ["a", "b"]}}))
        self.assertEqual(oracle_difference(first, {**header, "m_Structure": {"labels": ["a", "c"]}}),
                         "labels[1]: value differs")


class ExportAuditTests(unittest.TestCase):
    def test_builtin_pointer_requires_matching_collection_type_and_source_id(self):
        with TemporaryDirectory() as path:
            owner = "unity default resources"
            project = Project(Path(path), {(owner, 7), ("Resources/unity_builtin_extra", 8)})
            pointer = {"fileID": "7", "guid": BUILTIN_GUIDS[owner], "type": "0"}
            self.assertEqual(project.pointer("scene", pointer), (owner, 7))
            self.assertEqual(project.pointer("scene", {**pointer, "fileID": "8"}), (None, 8))
            self.assertEqual(project.pointer("scene", {**pointer, "type": "2"}), (None, 7))

    def test_legacy_material_keeps_repeated_texture_properties(self):
        with TemporaryDirectory() as path:
            asset = Path(path) / "material.mat"
            asset.write_text(
                "--- !u!21 &2100000\nMaterial:\n  m_SavedProperties:\n    m_TexEnvs:\n"
                "      data: {first: {name: _Main}, second: {m_Texture: {fileID: 1}}}\n"
                "      data: {first: {name: _Detail}, second: {m_Texture: {fileID: 2}}}\n",
                encoding="utf-8",
            )
            textures = documents(asset)[2100000][1]["m_SavedProperties"]["m_TexEnvs"]
            self.assertEqual([(t["first"]["name"], t["second"]["m_Texture"]["fileID"]) for t in textures],
                             [("_Main", "1"), ("_Detail", "2")])

    def test_material_repair_changes_only_verified_scene_slots(self):
        old = flow_pointer(REDIRECT)
        new = {"fileID": "2100000", "guid": "a" * 32, "type": "2"}
        renderer = "MeshRenderer:\n  m_Materials:\n  - " + old + "\n"
        untouched = "--- !u!23 &8 stripped\n" + renderer
        text = "--- !u!23 &7\n" + renderer + untouched
        exported = {7: (23, {"m_Materials": [REDIRECT]})}
        repaired = patch_material_slots(text, exported, {7: [0]}, new)
        self.assertEqual(repaired, "--- !u!23 &7\n" + renderer.replace(old, flow_pointer(new)) + untouched)
        with self.assertRaisesRegex(ValueError, "does not match original renderer slots"):
            patch_material_slots(text, exported, {7: [1]}, new)

    def test_resource_repair_preserves_dots_spaces_and_meta_and_refuses_unsafe_plans(self):
        src = "Assets/Resources/voice/a.b.mp3"
        project = SimpleNamespace(files={src, src + ".meta"})
        row = {"status": "missing_key", "key": "Voice/A.B ", "candidateTrimmedPath": src,
               "candidatePayloadMatches": True}
        dst = "Assets/Resources/Voice/A.B .mp3"
        self.assertEqual(resource_copy_plan(project, [row]), [(src, dst), (src + ".meta", dst + ".meta")])
        with self.assertRaisesRegex(ValueError, "unsafe relative"):
            resource_copy_plan(project, [{**row, "key": "Voice/../A.B"}])
        with self.assertRaisesRegex(ValueError, "missing or colliding"):
            resource_copy_plan(project, [row, row])
        with self.assertRaisesRegex(ValueError, "no verified export asset"):
            resource_copy_plan(project, [{**row, "candidatePayloadMatches": False}])

    def test_compares_packed_array_using_its_declared_element_width(self):
        schema = {"type": "array", "element": {"type": "int"}}
        self.assertEqual(compare_values([1, -2], "01000000feffffff", None, schema=schema), [])
        self.assertEqual(compare_values([1, -2], "01000000fdffffff", None, schema=schema)[0]["status"],
                         "packed_array_mismatch")
        self.assertEqual(compare_values([1, -2], "01fe", None, schema=schema)[0]["status"],
                         "packed_array_mismatch")

    def test_legacy_float_text_can_round_trip_to_same_float32(self):
        value = struct.unpack("<f", struct.pack("<f", 1234.1234))[0]
        self.assertEqual(compare_values(value, "1234.1234", None), [])
        self.assertTrue(compare_values(value, "1234.125", None))

    def test_canonical_diff_accepts_guid_and_timestamp_but_not_target_or_field_changes(self):
        guid_a, guid_b = "1" * 32, "2" * 32
        a = SimpleNamespace(guid_to_paths={guid_a: ["Assets/A.asset"]})
        b = SimpleNamespace(guid_to_paths={guid_b: ["Assets/A.asset"]})
        payload = "guid: {}\ntimeCreated: {}\n  enabled: {}\n"
        left = canonical_yaml(a, "Assets/A.asset.meta", payload.format(guid_a, 100, 1).encode())
        self.assertEqual(left, canonical_yaml(b, "Assets/A.asset.meta", payload.format(guid_b, 200, 1).encode()))
        self.assertNotEqual(left, canonical_yaml(b, "Assets/A.asset.meta", payload.format(guid_b, 200, 0).encode()))
        b.guid_to_paths[guid_b] = ["Assets/B.asset"]
        self.assertNotEqual(left, canonical_yaml(b, "Assets/A.asset.meta", payload.format(guid_b, 200, 1).encode()))


class IndexTests(unittest.TestCase):
    def test_reference_scopes_path_ids_and_handles_builtin_alias(self):
        names = {"unity_builtin_extra": ("Resources/unity_builtin_extra",)}
        ids = {"level5": {7}, "Resources/unity_builtin_extra": {8}}
        externals = ["resources/unity_builtin_extra"]
        self.assertEqual(resolve(0, 7, "level5", externals, names, ids), ("level5", "resolved"))
        self.assertEqual(resolve(1, 7, "level5", externals, names, ids),
                         ("Resources/unity_builtin_extra", "missing_object"))
        self.assertEqual(resolve(1, 8, "level5", externals, names, ids),
                         ("Resources/unity_builtin_extra", "resolved"))
        self.assertEqual(resolve(2, 8, "level5", externals, names, ids), (None, "invalid_file_id"))
        self.assertEqual(resolve(2, 0, "level5", externals, names, ids), (None, "null"))

    def test_legacy_audio_uses_inline_data_or_own_sidecar(self):
        def obj(size, tail):
            payload = struct.pack("<i4sii??2xii", 3, b"abc\0", 2, 13, False, False, 2, size) + tail
            return SimpleNamespace(get_raw_data=lambda: payload, byte_size=len(payload),
                                   reader=SimpleNamespace(endian="<"))

        self.assertEqual(legacy_audio(obj(5, b"audio\0\0\0"), "clip"), ("inline", (None, None, 5)))
        self.assertEqual(legacy_audio(obj(100, struct.pack("<I", 12)), "clip"),
                         ("stream", ("clip.resS", 12, 100)))
        with self.assertRaisesRegex(ValueError, "unrecognized"):
            legacy_audio(obj(100, b"ab"), "clip")

    def test_stream_checks_range_and_real_read(self):
        with TemporaryDirectory() as path:
            data = Path(path)
            (data / "a.resS").write_bytes(b"abcde")
            sizes = {"a.resS": 5}
            self.assertEqual(stream_status(data, sizes, "a.resS", 2, 3), (5, "readable"))
            self.assertEqual(stream_status(data, sizes, "a.resS", 2, 4), (5, "outside_stream"))
            self.assertEqual(stream_status(data, sizes, "b.resS", 0, 3), (None, "missing_stream"))
            (data / "a.resS").write_bytes(b"abcd")
            self.assertEqual(stream_status(data, sizes, "a.resS", 2, 3), (5, "short_read"))
