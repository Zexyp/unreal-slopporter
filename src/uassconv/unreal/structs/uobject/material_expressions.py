import ctypes
from typing import Any
from dataclasses import dataclass
from collections import defaultdict
from pprint import pprint
import sys
import struct

from . import FName
from .. import FPackageIndex

# Engine/Source/Runtime/Engine/Public/Materials/MaterialExpression.h

class FExpressionInput(ctypes.LittleEndianStructure):
    """36 bytes: Base input pin struct on all UMaterialExpression nodes."""
    _pack_ = 1
    _fields_ = [
        ("expression", FPackageIndex),
        ("output_index", ctypes.c_int32),
        ("input_name", FName),
        ("mask", ctypes.c_int32),
        ("mask_r", ctypes.c_int32),
        ("mask_g", ctypes.c_int32),
        ("mask_b", ctypes.c_int32),
        ("mask_a", ctypes.c_int32),
    ]

class FExpressionOutput(ctypes.LittleEndianStructure):
    """28 bytes: Output pin descriptor inside UMaterialExpression::Outputs."""
    _pack_ = 1
    _fields_ = [
        ("output_name", FName),
        ("mask", ctypes.c_int32),
        ("mask_r", ctypes.c_int32),
        ("mask_g", ctypes.c_int32),
        ("mask_b", ctypes.c_int32),
        ("mask_a", ctypes.c_int32),
    ]

@dataclass
class FunctionInputBinding:
    input_id: tuple[int, int, int, int] = None
    input_name: str = None
    expr_input: FExpressionInput = None

@dataclass
class MaterialExpression:
    package_path: str = None
    export_index: int = None
    name: str = None
    class_name: str = None
    inputs: dict[str, FExpressionInput] = None
    array_inputs: dict[str, list[FExpressionInput]] = None
    outputs: list[FExpressionOutput] = None
    properties: dict[str, Any] = None
    material_function_path: str = None
    function_inputs: list[FunctionInputBinding] = None
    function_output_ids: list[tuple[int, int, int, int]] = None
    function_pin_id: tuple[int, int, int, int] = None

@dataclass
class NodeLink:
    from_node: MaterialExpression = None
    from_output_index: int = None
    to_node: MaterialExpression = None
    to_input_name: str = None
    expr_input: FExpressionInput = None

def _unpack_array(cls, buf: bytes | bytearray | memoryview, reg, count: int) -> list:
    elem_size = ctypes.sizeof(cls)
    data_start = reg.source_start + reg.size - (count * elem_size)
    return [cls.from_buffer_copy(buf, data_start + i * elem_size) for i in range(count)]

def _guid_from_fields(fields: dict) -> tuple[int, int, int, int]:
    return (fields["A"], fields["B"], fields["C"], fields["D"])

def _resolve_import_package_path(document, val: dict) -> str | None:
    ref = val["value"]
    if not isinstance(ref, dict) or "import_index" not in ref:
        return None
    imp_idx = ref["import_index"]
    for dep in document.dependencies:
        if dep.index == imp_idx:
            return dep.package_name
    return None

def _extract_function_inputs(entry, uasset_bytes: bytes | bytearray | memoryview) -> list[FunctionInputBinding]:
    items = entry.value["value"]
    reg = entry.value_region
    bindings: list[FunctionInputBinding] = []
    if not items or reg is None:
        return bindings

    region_bytes = bytes(memoryview(uasset_bytes)[reg.source_start : reg.source_start + reg.size])
    for idx, item in enumerate(items):
        f = item["fields"]
        guid = _guid_from_fields(f["ExpressionInputId"]["fields"])
        guid_pos = region_bytes.find(struct.pack("<IIII", *guid))
        if guid_pos != -1:
            tag_offset = guid_pos + 16
            # FPropertyTag for StructProperty: Name(8) + Type(8) + Size(4) + ArrayIndex(4) + StructName(8) + StructGuid(16) + HasPropertyGuid(1) = 49 bytes
            has_prop_guid = region_bytes[tag_offset + 48]
            input_offset = reg.source_start + tag_offset + 49 + (16 if has_prop_guid else 0)
            inp_struct = FExpressionInput.from_buffer_copy(uasset_bytes, input_offset)
            bindings.append(FunctionInputBinding(guid, f"FunctionInputs[{idx}]", inp_struct))
    return bindings

def parse_material_expression(obj, uasset_bytes: bytes | bytearray | memoryview, document) -> MaterialExpression:
    result = MaterialExpression()
    result.package_path = document.package.name
    result.export_index = obj.table_index
    result.name = obj.name
    result.class_name = obj.class_name
    result.inputs = {}
    result.array_inputs = {}
    result.outputs = []
    result.properties = {}
    result.function_inputs = []
    result.function_output_ids = []

    for entry in obj.properties.entries:
        val = entry.value
        reg = entry.value_region
        if not isinstance(val, dict):
            continue

        if val["kind"] == "struct" and val["struct_type"].endswith("Input"):
            if reg is not None and reg.size >= ctypes.sizeof(FExpressionInput):
                result.inputs[entry.name] = FExpressionInput.from_buffer_copy(uasset_bytes, reg.source_start)
            continue

        if "type" in val and val["type"] == "ArrayProperty" and reg is not None:
            items = val["value"]
            if entry.name == "Outputs" and reg.size >= 4 + len(items) * ctypes.sizeof(FExpressionOutput):
                result.outputs = _unpack_array(FExpressionOutput, uasset_bytes, reg, len(items))
                continue

            if (
                items
                and isinstance(items[0], dict)
                and "struct_type" in items[0]
                and items[0]["struct_type"].endswith("Input")
                and not items[0]["fields"]
                and reg.size >= 4 + len(items) * ctypes.sizeof(FExpressionInput)
            ):
                result.array_inputs[entry.name] = _unpack_array(FExpressionInput, uasset_bytes, reg, len(items))
                continue

            if entry.name == "FunctionInputs":
                result.function_inputs = _extract_function_inputs(entry, uasset_bytes)
                continue

            if entry.name == "FunctionOutputs":
                for item in items:
                    f = item["fields"]
                    if "ExpressionOutputId" in f:
                        result.function_output_ids.append(_guid_from_fields(f["ExpressionOutputId"]["fields"]))
                continue

        if entry.name == "MaterialFunction":
            result.material_function_path = _resolve_import_package_path(document, val)

        if entry.name == "Id" and "struct_type" in val and val["struct_type"] == "Guid":
            result.function_pin_id = _guid_from_fields(val["fields"])

        if "value" in val:
            result.properties[entry.name] = val["value"]
        elif "fields" in val:
            result.properties[entry.name] = val["fields"]

    return result

def link_all_materials(assets_by_path: dict[str, dict[int, MaterialExpression]]) -> list[NodeLink]:
    links: list[NodeLink] = []

    for pkg_path, nodes in assets_by_path.items():
        for dst_node in nodes.values():
            local_inputs: list[tuple[str, FExpressionInput]] = list(dst_node.inputs.items())
            for arr_name, arr_items in dst_node.array_inputs.items():
                for i, inp in enumerate(arr_items):
                    local_inputs.append((f"{arr_name}[{i}]", inp))
            for fn_inp in dst_node.function_inputs:
                local_inputs.append((fn_inp.input_name, fn_inp.expr_input))

            for input_name, inp in local_inputs:
                if inp.expression.index > 0:
                    src_node = nodes[inp.expression.index - 1]
                    links.append(NodeLink(src_node, inp.output_index, dst_node, input_name, inp))

            if dst_node.material_function_path is not None and dst_node.material_function_path in assets_by_path:
                fn_nodes = assets_by_path[dst_node.material_function_path]
                fn_pins = {n.function_pin_id: n for n in fn_nodes.values() if n.function_pin_id is not None}

                for fn_inp in dst_node.function_inputs:
                    if fn_inp.input_id in fn_pins:
                        links.append(NodeLink(dst_node, 0, fn_pins[fn_inp.input_id], fn_inp.input_name))

                for out_idx, out_guid in enumerate(dst_node.function_output_ids):
                    if out_guid in fn_pins:
                        links.append(NodeLink(fn_pins[out_guid], 0, dst_node, f"Output[{out_idx}]"))

    return links
