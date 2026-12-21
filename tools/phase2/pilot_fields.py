"""Strict, read-only decoding for the Unity 4 MonoBehaviour pilot."""

import hashlib
import json
import math
import struct

from UnityPy.files.ObjectReader import get_typetree_node
from UnityPy.helpers.TypeTreeHelper import FUNCTION_READ_MAP, metaflag_is_aligned
from UnityPy.streams import EndianBinaryReader


HEADER = ("m_GameObject", "m_Enabled", "m_Script", "m_Name")


def array_element(node):
    if node.m_Children and node.m_Children[0].m_Type == "Array":
        array = node.m_Children[0]
        element = array.m_Children[1]
        # The generator uses "string" for both scalar strings and arrays of strings.
        if node.m_Type != "string" or element.m_Type != "char":
            return array, element
    return None


def describe(node):
    array = array_element(node)
    if array:
        return {"type": "array", "element": describe(array[1]),
                "align": bool(metaflag_is_aligned(array[0].m_MetaFlag) or metaflag_is_aligned(node.m_MetaFlag))}
    result = {"type": node.m_Type, "align": bool(metaflag_is_aligned(node.m_MetaFlag))}
    if node.m_Children and node.m_Type != "string":
        result["fields"] = [{"name": child.m_Name, **describe(child)} for child in node.m_Children]
    return result


def fingerprint(value):
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def read_fields(data, endian, nodes):
    reader = EndianBinaryReader(data, endian=endian)
    pointers = {}

    def fields(nodes, path):
        result = {}
        for node in nodes:
            name = node.m_Name
            if name in result:
                raise ValueError(f"{path}: duplicate field {name}")
            result[name] = read(node, f"{path}.{name}" if path else name)
        return result

    def read(node, field):
        offset = reader.Position
        array = array_element(node)
        align = metaflag_is_aligned(node.m_MetaFlag)
        ty = node.m_Type
        try:
            if array:
                count = reader.read_int()
                if not 0 <= count <= len(data) - reader.Position:
                    raise ValueError(f"invalid array length {count}")
            elif ty in {"string", "TypelessData"}:
                length = reader.read_int()
                if not 0 <= length <= len(data) - reader.Position:
                    raise ValueError(f"invalid {ty} length {length}")
                raw = bytes(reader.read_bytes(length))
                value = raw.decode("utf-8", "surrogateescape") if ty == "string" else raw.hex()
                align = align or ty == "string"
            elif ty in FUNCTION_READ_MAP:
                value = FUNCTION_READ_MAP[ty](reader)
            elif not node.m_Children:
                raise ValueError(f"unsupported leaf type {ty}")
        except (ValueError, EOFError, struct.error) as error:
            raise ValueError(f"{field} at {offset}/{len(data)}: {error}") from error
        if array:
            array_node, element = array
            value = [read(element, f"{field}[{i}]") for i in range(count)]
            align = align or metaflag_is_aligned(array_node.m_MetaFlag)
        elif ty not in FUNCTION_READ_MAP:
            value = fields(node.m_Children, field)
            if ty.startswith("PPtr<") and ty.endswith(">"):
                pointers[field] = ty[5:-1].removeprefix("$")
        if align:
            reader.align_stream()
        if reader.Position > len(data):
            raise ValueError(f"{field} at {offset}/{len(data)}: attempted to read through {reader.Position}")
        return value

    values = fields(nodes, "")
    if reader.Position != len(data):
        raise ValueError(f"consumed {reader.Position} of {len(data)} bytes")
    return values, pointers


def read_component(obj, generator, assembly, cls):
    if obj.version[:3] != (4, 7, 2):
        raise ValueError(f"unexpected MonoBehaviour format: Unity {obj.version}")
    base = get_typetree_node(obj.class_id, obj.version).m_Children
    embedded = obj.serialized_type.node if obj.serialized_type else None
    if embedded and any(node.m_Name not in HEADER for node in embedded.m_Children):
        nodes, source = embedded.m_Children, "embedded"
    else:
        generated = generator.get_nodes_up(assembly, cls).m_Children
        if tuple(node.m_Name for node in generated[:len(HEADER)]) != HEADER:
            raise ValueError("unexpected generated MonoBehaviour header")
        # Use the known engine layout: pad m_Enabled before reading m_Script.
        nodes, source = [*base, *generated[len(HEADER):]], "Unity 4 header + managed generator"
    values, pointers = read_fields(obj.get_raw_data(), obj.reader.endian, nodes)
    return values, pointers, source, [{"name": node.m_Name, **describe(node)} for node in nodes]


def first_difference(decoded, oracle, field=""):
    """Compare AssetRipper JSON without logging any decoded values."""
    if isinstance(decoded, dict) and isinstance(oracle, dict):
        if list(decoded) != list(oracle):
            return f"{field or 'root'}: field names/order differ"
        for key in decoded:
            if diff := first_difference(decoded[key], oracle[key], f"{field}.{key}" if field else key):
                return diff
    elif isinstance(decoded, list) and isinstance(oracle, list):
        if len(decoded) != len(oracle):
            return f"{field}: array length differs"
        for i, (left, right) in enumerate(zip(decoded, oracle)):
            if diff := first_difference(left, right, f"{field}[{i}]"):
                return diff
    elif isinstance(decoded, float) and not isinstance(oracle, bool) and isinstance(oracle, (float, int)):
        if not (math.isnan(decoded) and math.isnan(oracle)) and struct.pack("<f", decoded) != struct.pack("<f", oracle):
            return f"{field}: numeric value differs"
    elif decoded != oracle:
        return f"{field}: value differs"
    return None
