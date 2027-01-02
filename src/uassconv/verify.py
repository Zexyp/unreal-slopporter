from .unreal.structs import FMeshDescription, EAttributeType, read_string, MaterialExpression, NodeLink, ECompressedBufferCompressor, ECompressedBufferMethod, ECompressedBufferCompressionLevel, FCompressedBuffer
from collections import defaultdict

def _fmt_pkg_ref(prop: int | dict | None) -> str:
    val = prop.get("value") if isinstance(prop, dict) else prop
    if isinstance(val, dict):
        name = val.get("object_name", "<unnamed>")
        if "import_index" in val:
            return f"import={val['import_index']} ({name})"
        if "export_index" in val:
            return f"export={val['export_index']} ({name})"
        return str(val)
    if not isinstance(val, int) or val == 0:
        return "<none>"
    if val > 0:
        return f"export={val - 1}"
    return f"import={-val - 1}"

def _fmt_enum(prop: dict | str) -> str:
    val = prop["value"] if isinstance(prop, dict) and "value" in prop else prop
    if isinstance(val, dict):
        return val["value_name"]
    return str(val)

def get_prop(prop, default=None):
    if not isinstance(prop, dict):
        return default if prop is None else prop
    val = prop.get("value", default)
    if isinstance(val, dict) and "value_name" in val: # enums bs
        return val["value_name"]
    return val

def classify_texture_type(props: dict) -> str:
    compression = get_prop(props.get("CompressionSettings"), "TC_Default")
    lod_group = get_prop(props.get("LODGroup"), "TEXTUREGROUP_World")
    srgb = get_prop(props.get("SRGB"), True)
    #print(f"{compression=} {lod_group=} {srgb=}")

    if "TC_Normalmap" in compression or "NormalMap" in str(lod_group):
        return "Normal"
    if compression == "TC_Masks":
        return "Masks"
    if any(n in compression for n in ("TC_Grayscale", "TC_Alpha")):
        return "Mask"
    if any(n in compression for n in ("TC_Displacementmap", "TC_VectorDisplacementmap")):
        return "Displacement"
    if any(n in compression for n in ("TC_HDR", "TC_HDR_Compressed", "TC_HDR_F32")):
        return "HDR"
    if not srgb:
        return "Linear"
    return "Albedo"

def verify_byte_consumption(total_bytes: int, final_offset: int, start_offset: int = 0):
    consumed = final_offset - start_offset
    print(f"Buffer consumed: {consumed} / {total_bytes - start_offset} bytes (final_offset=0x{final_offset:X})")

def verify_mesh_description(obj, mesh: FMeshDescription) -> None:
    print(f"\n=== MeshDescription ({obj.name}) ===")
    for elem_type, containers in mesh.element_types.items():
        for ch_idx, container in enumerate(containers):
            active_count = sum(container.elements)
            print(f"\n=== {elem_type}[{ch_idx}] (active={active_count} / total={len(container.elements)}) ===")

            for attr_name, attr in container.attributes.items():
                ch0 = attr.channels[0] if attr.channels else None
                sample = "empty"

                if isinstance(ch0, memoryview) and len(ch0) > 0:
                    if attr.attribute_type == EAttributeType.VECTOR4F:
                        floats = ch0.cast("f")
                        sample = f"vec4[0]={tuple(round(x, 4) for x in floats[:4])} (len={len(floats)//4})"
                    elif attr.attribute_type == EAttributeType.VECTOR3F:
                        floats = ch0.cast("f")
                        sample = f"vec3[0]={tuple(round(x, 4) for x in floats[:3])} (len={len(floats)//3})"
                    elif attr.attribute_type == EAttributeType.VECTOR2F:
                        floats = ch0.cast("f")
                        sample = f"vec2[0]={tuple(round(x, 4) for x in floats[:2])} (len={len(floats)//2})"
                    elif attr.attribute_type == EAttributeType.FLOAT:
                        floats = ch0.cast("f")
                        sample = f"float[0]={floats[0]} (len={len(floats)})"
                    elif attr.attribute_type == EAttributeType.INT32:
                        ints = ch0.cast("i")
                        sample = f"int[:6]={list(ints[:6])} (len={len(ints)})"
                    elif attr.attribute_type == EAttributeType.BOOL:
                        bools = ch0.cast("B")
                        sample = f"bool[:4]={list(bools[:4])} (len={len(bools)})"
                    elif attr.attribute_type == EAttributeType.NAME:
                        raw = bytes(ch0)
                        # First FString's 4-byte length sits right before raw; subsequent strings include their 4-byte length
                        first_end = raw.find(b"\x00")
                        names = [raw[:first_end].decode("utf-8", errors="replace")]
                        pos = first_end + 1
                        while pos + 4 <= len(raw):
                            s, pos = read_string(memoryview(raw), pos)
                            names.append(s)
                        sample = f"names={names!r}"
                    else:
                        sample = f"raw_len={len(ch0)} bytes"

                elif isinstance(ch0, list) and len(ch0) > 0:
                    first = list(ch0[0]) if isinstance(ch0[0], memoryview) else ch0[0]
                    sample = f"item[0]={first!r} (len={len(ch0)})"

                print(f"  {attr_name:<28} | type={attr.attribute_type} | channels={attr.num_channels} | {sample}")


def verify_static_mesh(obj, lods: list[dict]) -> None:
    print(f"\n=== StaticMesh ({obj.name}) ===")

    if "HiResSourceModel" in obj.properties:
        hires_pkg_idx = obj.properties["HiResSourceModel"]["fields"]["StaticMeshDescriptionBulkData"]
        print("\n=== HiResSourceModel ===")
        print(f"  {'BulkData':<28} | {_fmt_pkg_ref(hires_pkg_idx)}")

    print(f"\n=== LODs (count={len(lods)}) ===")
    for i, lod in enumerate(lods):
        exp_id = lod["static_mesh_description_bulk_data"]
        ref = f"export={exp_id}" if exp_id is not None else "<none>"
        screen = lod["screen_size"]
        src_file = lod["source_import_filename"] or "<none>"
        print(f"  {f'LOD[{i}]':<28} | {ref:<12} | screen={screen}, file={src_file!r}")

    materials = [m["fields"] for m in obj.properties["StaticMaterials"]["value"]]
    print(f"\n=== StaticMaterials (count={len(materials)}) ===")
    for slot_idx, mat in enumerate(materials):
        label = f"Slot[{slot_idx}] {mat['MaterialSlotName']}"
        ref = _fmt_pkg_ref(mat["MaterialInterface"])
        imp_name = mat["ImportedMaterialSlotName"]
        print(f"  {label:<28} | {ref:<12} | imported={imp_name!r}")

    bounds = obj.properties["ExtendedBounds"]["fields"]
    origin = bounds["Origin"]["fields"]
    extent = bounds["BoxExtent"]["fields"]
    radius = bounds["SphereRadius"]
    print("\n=== ExtendedBounds ===")
    print(f"  {'Origin':<28} | ({origin['X']:.3f}, {origin['Y']:.3f}, {origin['Z']:.3f})")
    print(f"  {'BoxExtent':<28} | ({extent['X']:.3f}, {extent['Y']:.3f}, {extent['Z']:.3f})")
    print(f"  {'SphereRadius':<28} | {radius:.3f}")

    print("\n=== References ===")
    print(f"  {'AssetImportData':<28} | {_fmt_pkg_ref(obj.properties.get('AssetImportData'))}")
    print(f"  {'ThumbnailInfo':<28} | {_fmt_pkg_ref(obj.properties.get('ThumbnailInfo'))}")

def verify_material_instance_constant(obj) -> None:
    props = obj.properties

    print(f"\n=== MaterialInstanceConstant ({obj.name}) ===")
    print(f"  {'Parent':<28} | {_fmt_pkg_ref(props['Parent'])}")
    if "bHasStaticPermutationResource" in props:
        print(f"  {'StaticPermutationResource':<28} | {props['bHasStaticPermutationResource']['value']}")

    if "BasePropertyOverrides" in props:
        overrides = props["BasePropertyOverrides"]["fields"]
        print(f"\n=== BasePropertyOverrides (count={len(overrides)}) ===")
        for k, v in overrides.items():
            val = _fmt_enum(v) if isinstance(v, dict) else v
            print(f"  {k:<28} | {val}")

    if "ScalarParameterValues" in props:
        scalars = [f["fields"] for f in props["ScalarParameterValues"]["value"]]
        print(f"\n=== ScalarParameterValues (count={len(scalars)}) ===")
        for i, p in enumerate(scalars):
            label = f"[{i}] {p['ParameterInfo']['fields']['Name']}"
            print(f"  {label:<28} | {p['ParameterValue']:.4f}")

    if "VectorParameterValues" in props:
        vectors = [f["fields"] for f in props["VectorParameterValues"]["value"]]
        print(f"\n=== VectorParameterValues (count={len(vectors)}) ===")
        for i, p in enumerate(vectors):
            label = f"[{i}] {p['ParameterInfo']['fields']['Name']}"
            vec = p["ParameterValue"]["fields"]
            print(f"  {label:<28} | ({vec['R']:.3f}, {vec['G']:.3f}, {vec['B']:.3f}, {vec['A']:.3f})")

    if "TextureParameterValues" in props:
        textures = [f["fields"] for f in props["TextureParameterValues"]["value"]]
        print(f"\n=== TextureParameterValues (count={len(textures)}) ===")
        for i, p in enumerate(textures):
            label = f"[{i}] {p['ParameterInfo']['fields']['Name']}"
            print(f"  {label:<28} | {_fmt_pkg_ref(p['ParameterValue'])}")

    refs = [k for k in ("EditorOnlyData", "ThumbnailInfo") if k in props]
    if refs:
        print("\n=== References ===")
        for ref in refs:
            print(f"  {ref:<28} | {_fmt_pkg_ref(props[ref])}")


def verify_material(obj) -> None:
    props = obj.properties

    print(f"\n=== Material ({obj.name}) ===")
    if "BlendMode" in props:
        print(f"  {'BlendMode':<28} | {_fmt_enum(props['BlendMode'])}")
    if "OpacityMaskClipValue" in props:
        print(f"  {'OpacityMaskClipValue':<28} | {props['OpacityMaskClipValue']['value']:.4f}")
    if "TwoSided" in props:
        print(f"  {'TwoSided':<28} | {props['TwoSided']['value']}")

    refs = [k for k in ("EditorOnlyData", "ThumbnailInfo") if k in props]
    if refs:
        print("\n=== References ===")
        for ref in refs:
            print(f"  {ref:<28} | {_fmt_pkg_ref(props[ref])}")

def verify_material_tree(root: MaterialExpression | None, links: list[NodeLink]) -> None:
    if root is None:
        print(f"\n=== MaterialTree (<empty>) ===")
        print("  <no expression graph>")
        return

    incoming: dict[tuple[str, int], list[NodeLink]] = defaultdict(list)
    for link in links:
        incoming[(link.to_node.package_path, link.to_node.export_index)].append(link)

    def short_pkg(pkg_path: str) -> str:
        return pkg_path.rsplit("/", 1)[-1] if pkg_path else "<unknown>"

    def node_label(node: MaterialExpression) -> str:
        p = node.properties
        details = []
        if "ParameterName" in p:
            details.append(f"param={p['ParameterName']!r}")
        if "DefaultValue" in p:
            details.append(f"default={p['DefaultValue']}")
        if "R" in p and "DefaultValue" not in p:
            details.append(f"val={p['R']}")
        if node.material_function_path:
            details.append(f"func={node.material_function_path!r}")
        if "Desc" in p and p["Desc"]:
            details.append(f"desc={p['Desc']!r}")
        suffix = f" ({', '.join(details)})" if details else ""
        cls_name = node.class_name.removeprefix("MaterialExpression")
        return f"{cls_name} [{short_pkg(node.package_path)}:{node.export_index}]{suffix}"

    def print_file_split(prefix: str, text: str) -> None:
        label = f" {text} "
        total_width = max(80, len(prefix) + len(label) + 4)
        raw_line = "-" * total_width
        pos = len(prefix)
        line = list(raw_line[:pos] + label + raw_line[pos + len(label) :])
        for idx, ch in enumerate(prefix):
            if ch == "│":
                line[idx] = "│"
        print("".join(line))

    def walk(
        node: MaterialExpression,
        prefix: str = "",
        visited: set[tuple[str, int]] | None = None,
        requested_out_idx: int | None = None,
        file_stack: list[str] | None = None,
    ) -> None:
        if visited is None:
            visited = set()
        if file_stack is None:
            file_stack = [node.package_path]

        key = (node.package_path, node.export_index)
        if key in visited:
            print(f"{prefix}└── ↺ {node.class_name.removeprefix('MaterialExpression')} [{short_pkg(node.package_path)}:{node.export_index}] (already expanded)")
            return
        visited.add(key)

        node_links = incoming.get(key, [])
        if node.class_name == "MaterialExpressionMaterialFunctionCall" and requested_out_idx is not None:
            expected_pin = f"Output[{requested_out_idx}]"
            node_links = [lnk for lnk in node_links if lnk.to_input_name == expected_pin]

        for i, link in enumerate(node_links):
            is_last = i == len(node_links) - 1
            branch = "└── " if is_last else "├── "
            next_prefix = prefix + ("    " if is_last else "│   ")
            target_pkg = link.from_node.package_path
            target_key = (target_pkg, link.from_node.export_index)

            if target_key in visited:
                print(f"{prefix}{branch}{link.to_input_name} <- ↺ {node_label(link.from_node)} [out={link.from_output_index}] (already expanded)")
                continue

            entering_nested_file = target_pkg != node.package_path and target_pkg not in file_stack

            if entering_nested_file:
                display_path = target_pkg or "<unknown>"
                print_file_split(prefix + "│   ", f">>> {short_pkg(display_path)} ({display_path})")
                file_stack.append(target_pkg)

            print(f"{prefix}{branch}{link.to_input_name} <- {node_label(link.from_node)} [out={link.from_output_index}]")
            walk(link.from_node, next_prefix, visited, link.from_output_index, file_stack)

            if entering_nested_file:
                file_stack.pop()
                print_file_split(next_prefix, f"<<< end {short_pkg(target_pkg)}")


    print(f"\n=== MaterialTree ({root.name} @ {root.package_path or '<unknown>'}) ===")
    walk(root)

def verify_texture(obj, decompressed: bytes) -> None:
    props = obj.properties
    magic_bytes = decompressed[:16]
    magic_hex = magic_bytes.hex(" ")
    magic_ascii = "".join(chr(b) if 32 <= b < 127 else "." for b in magic_bytes)
    tex_type = classify_texture_type(props)

    print(f"\n=== Texture ({obj.name}) ===")
    print(f"  {'Classified As':<20} | {tex_type}")
    if "SizeX" in props and "SizeY" in props:
        print(f"  {'Size':<20} | {props['SizeX']['value']}x{props['SizeY']['value']}")
    if "ImportedSize" in props:
        sz = props["ImportedSize"]["fields"]
        print(f"  {'Imported Size':<20} | {sz['X']}x{sz['Y']}")
    if "CompressionSettings" in props:
        comp = props["CompressionSettings"]["value"]["value_name"].rsplit("::", 1)[-1]
        print(f"  {'Compression':<20} | {comp}")
    if "SRGB" in props:
        print(f"  {'SRGB':<20} | {props['SRGB']['value']}")
    psource = props["Source"]["fields"]
    print("  Source")
    if "Format" in psource:
        print(f"  {'  Format':<20} | {_fmt_enum(psource["Format"])}")
    if "CompressionFormat" in psource:
        print(f"  {'  CompressionFormat':<20} | {_fmt_enum(psource["CompressionFormat"])}")
    print(f"  {'Decompressed Size':<20} | {len(decompressed)} bytes")
    print(f"  {'Magic (Hex)':<20} | {magic_hex}")
    print(f"  {'Magic (ASCII)':<20} | {magic_ascii!r}")

def verify_compressed_buffer(header: FCompressedBuffer.FHeader, blocks: list[tuple[int, int, int]]) -> None:
    method_name = (
        ECompressedBufferMethod(header.method).name
        if header.method in ECompressedBufferMethod._value2member_map_
        else f"UNKNOWN({header.method})"
    )
    level_name = (
        ECompressedBufferCompressionLevel(header.compression_level).name
        if header.compression_level in ECompressedBufferCompressionLevel._value2member_map_
        else f"UNKNOWN({header.compression_level})"
    )
    ratio = (header.total_compressed_size / header.total_raw_size * 100.0) if header.total_raw_size > 0 else 0.0

    if not blocks:
        blocks_sample = "empty"
    elif len(blocks) == 1:
        off, comp, raw = blocks[0]
        blocks_sample = f"[0]=(offset={off}, {comp}B->{raw}B) (len=1)"
    else:
        off0, comp0, raw0 = blocks[0]
        off_last, comp_last, raw_last = blocks[-1]
        blocks_sample = f"[0]=(offset={off0}, {comp0}B->{raw0}B) .. [{len(blocks)-1}]=(offset={off_last}, {comp_last}B->{raw_last}B) (len={len(blocks)})"

    print("\n=== CompressedBuffer ===")
    print(f"  {'Method':<22} | {method_name} ({header.method})")
    print(f"  {'Compression Level':<22} | {level_name} ({header.compression_level})")
    print(f"  {'Size':<22} | {header.total_compressed_size} B / {header.total_raw_size} B ({ratio:.1f}%)")
    print(f"  {'Blocks':<22} | {blocks_sample}")