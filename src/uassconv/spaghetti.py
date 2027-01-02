import os
import sys
import json
import struct
from pprint import pprint
from typing import Callable, TextIO

# #9448FF
import uasset_read
from uasset_read.models.byte_ranges import ByteScope
from uasset_read.models.properties import PropertyBag

from .unreal.structs import *
from .verify import *
from .common import *
from . import log_error, log_warning
from .tools import decompress_compressed_buffer

def get_prop_byte_range(scope: ByteScope, properties: PropertyBag, prop_name: str) -> tuple[int, int]:
    prop_names = [
        name for name, _ in properties.items()
        if not name.endswith("__skipped")
    ]
    if prop_name not in prop_names:
        raise KeyError(f"Property '{prop_name}' not found in serialized properties: {prop_names}")

    prop_idx = prop_names.index(prop_name)
    value_regions = [
        r for r in scope.leaves
        if r.feature == "property_value"
    ]

    region = value_regions[prop_idx]
    return region.start, region.size

def collect_raw_assets(uasset_path):
    global la_img_num, la_obj_num

    document = uasset_read.parse_package_document(uasset_path)
    print("\n### spaghetti ###")
    print(f"working on: {document.package.name}")
    print(f"{f"engine_version":<32}: {document.package.engine_version}\n{f"compatible_engine_version":<32}: {document.package.compatible_engine_version}")
    
    with open(uasset_path, "rb") as f:
        uasset_bytes = f.read()
    
    try:
        trailer_header, trailer_payload_start, trailer_footer = parse_package_trailer(uasset_bytes)
    except Exception as e:
        trailer_header, trailer_payload_start, trailer_footer = (None, None, None)
        log_warning(f"trailer: {type(e).__name__}: {e}")
    
    for diag in document.diagnostics:
        if diag.severity == "warning":
            log_warning(f"[{diag.code}] {diag.message}")
        else:
            log_error(f"[{diag.code}] {diag.message}")

    print("\n### dependencies ###")
    for d in document.dependencies:
        print(f"import: {d.index:>3} | {f"{d.class_name}":<32} | {d.object_name} ({d.package_name})")

    print("\n### exports ###")
    for o in document.objects:
        print(f"export: {o.table_index:>3} | {f"{o.class_name}":<32} | {o.name}")

    assets = {
        "textures": [],
        "meshes": [],
        "materials": [],
        "material_instances": [],
        "material_nodes": [],
        "models": [],
    }

    # collect definitions
    for obj in document.objects:
        assert obj.class_name == "Texture2D" or not obj.class_name.startswith("Texture")
        #assert obj.class_name == "SkeletalMesh"

        scopes = document.byte_accounting.scopes[obj.id]

        if obj.class_name.startswith("MaterialExpression"):
            expression = parse_material_expression(obj, uasset_bytes, document)

            result = UAssetInfo(uasset_path, document.package.name, obj.table_index)
            result.obj = obj
            result.extra = expression
            
            assets["material_nodes"].append(result)

        elif obj.class_name == "Material":
            result = UAssetInfo(uasset_path, document.package.name, obj.table_index)
            result.obj = obj
            
            assets["materials"].append(result)

        elif obj.class_name == "MaterialInstanceConstant":
            texture_mapping = {}
            if "TextureParameterValues" in obj.properties:
                textures = [f["fields"] for f in obj.properties["TextureParameterValues"]["value"]]
                for i, p in enumerate(textures):
                    key = p['ParameterInfo']['fields']['Name']
                    val = p['ParameterValue']
                    assert val < 0
                    texture_mapping[key] = next(d.package_name for d in document.dependencies if d.index == -val - 1)
            
            result = UAssetInfo(uasset_path, document.package.name, obj.table_index)
            result.obj = obj
            result.extra = texture_mapping

            assets["material_instances"].append(result)
            
        elif obj.class_name == "StaticMesh": # clusterfuck
            names = read_name_map(uasset_bytes)

            source_models_start, source_models_size = get_prop_byte_range(scopes, obj.properties, "SourceModels")
            lods = static_mesh_prop_source_models(uasset_bytes, source_models_start, source_models_size, names)

            material_mapping = {}
            materials = [m["fields"] for m in obj.properties["StaticMaterials"]["value"]]
            for m in materials:
                key = m["MaterialSlotName"]
                val = m["MaterialInterface"]
                assert val < 0
                material_mapping[key] = next(d.package_name for d in document.dependencies if d.index == -val - 1)

            result = UAssetInfo(uasset_path, document.package.name, obj.table_index)
            result.obj = obj
            result.extra = (lods, material_mapping)
            
            assets["models"].append(result)
            
        elif obj.class_name == "StaticMeshDescriptionBulkData" and trailer_header != None:
            unconsumed = next(r for r in scopes.leaves if r.status == "opaque")
            tail_start = unconsumed.start

            mesh_description_bulk_data = UStaticMeshDescriptionBulkData.from_buffer_copy(uasset_bytes, tail_start)

            io_hash = mesh_description_bulk_data.bulk_data.payload_content_id
            buffer_entry = next(
                (r for r in trailer_header.lookup_table_array if bytes(r.identifier) == bytes(io_hash)),
                None
            )
            if buffer_entry is None:
                print(f"No suitable buffer entry")
                continue
            
            base = trailer_payload_start + buffer_entry.offset_in_file
            cbuf_header, cbuf_data_blocks = parse_compressed_buffer(uasset_bytes, base)

            cpprint(mesh_description_bulk_data)
            cpprint(cbuf_header)

            result = UAssetInfo(uasset_path, document.package.name, obj.table_index)
            result.obj = obj
            result.extra = (cbuf_header, cbuf_data_blocks)
            
            assets["meshes"].append(result)

        elif obj.class_name == "Texture2D" and trailer_header != None:
            unconsumed = next(r for r in scopes.leaves if r.status == "opaque")
            tail_start = unconsumed.start

            texture_2d = UTexture2D.from_buffer_copy(uasset_bytes, tail_start)

            io_hash = texture_2d.bulk_data.payload_content_id
            buffer_entry = next(r for r in trailer_header.lookup_table_array if bytes(r.identifier) == bytes(io_hash))

            base = trailer_payload_start + buffer_entry.offset_in_file
            cbuf_header, cbuf_data_blocks = parse_compressed_buffer(uasset_bytes, base)

            cpprint(texture_2d)
            cpprint(cbuf_header)

            result = UAssetInfo(uasset_path, document.package.name, obj.table_index)
            result.obj = obj
            result.extra = (cbuf_header, cbuf_data_blocks)
            
            assets["textures"].append(result)

    return assets

def directory_assets(directory, current_file_callback: Callable[[str], None] = None):
    source = directory
    assets = {}
    # sometimes package and name are unusable
    for root, dirs, files in os.walk(source):
        for f in files:
            if not f.endswith(".uasset"):
                continue

            if current_file_callback:
                current_file_callback(f)

            new = collect_raw_assets(os.path.join(root, f))
            
            for k, v in new.items():
                assets.setdefault(k, []).extend(v)

    print("\nend")

    return assets

def assemble_assets(assets: dict[str, list[UAssetInfo]], verify: bool = False):
    def fmt_enum(v):
        if v is None:
            return None
        return v.split("::", 1)[1]

    _DECOMPRESS_VERIFY = True

    result = {
        "meshes": [],
        "textures": [],
        "material_instances": [],
        "material_nodes": [],
        "material_links": [],
        "materials": [],
        "models": [],
    }

    def clean_header(title: str, fill: str = "=", width: int = 80) -> str:
        inner_width = width - 4
        border = f"# {fill * inner_width} #"
        middle = f"# {title.center(inner_width)} #"
        return f"\n{border}\n{middle}\n{border}\n"

    def _assemble_meshes() -> dict[str, dict[int, Mesh]]:
        if verify:
            print(clean_header("Meshes"))

        meshes_by_pkg: dict[str, dict[int, Mesh]] = {}

        for mesh_asset in assets["meshes"]:
            cbuf_header, cbuf_data_blocks = mesh_asset.extra
            r_mesh = Mesh(
                file=mesh_asset.file,
                name=mesh_asset.obj.name,
                compressed_data=CompressedDataPointer(
                    blocks=cbuf_data_blocks,
                    raw_size=cbuf_header.total_raw_size,
                    method=cbuf_header.method,
                ),
            )
            meshes_by_pkg.setdefault(mesh_asset.package_name, {})[mesh_asset.export_index] = r_mesh
            result["meshes"].append(r_mesh)

            if verify and _DECOMPRESS_VERIFY:
                with open(mesh_asset.file, "rb") as f:
                    uasset_bytes = f.read()
                verify_compressed_buffer(cbuf_header, cbuf_data_blocks)
                decompressed = decompress_compressed_buffer(
                    uasset_bytes, cbuf_header.method, cbuf_header.total_raw_size, cbuf_data_blocks
                )
                mesh, _ = parse_mesh_description(decompressed)
                verify_mesh_description(mesh_asset.obj, mesh)

        return meshes_by_pkg

    def _assemble_textures() -> dict[str, dict[int, Texture]]:
        if verify:
            print(clean_header("Textures"))

        textures_by_pkg: dict[str, dict[int, Texture]] = {}

        for tex_asset in assets["textures"]:
            (cbuf_header, cbuf_data_blocks) = tex_asset.extra
            #assert tex_asset.properties["bFlipGreenChannel"]["value"] == False

            format = fmt_enum(tex_asset.obj.properties["Source"]["fields"]["Format"]["value_name"])
            compression_format = fmt_enum(tex_asset.obj.properties["Source"]["fields"].get("CompressionFormat", {}).get("value_name")) or "TSCF_None"

            is_bgr = (
                format.endswith("TSF_BGRA8")
                and compression_format.endswith(("TSCF_PNG", "TSCF_None"))
            )

            r_texture = Texture(
                file=tex_asset.file,
                name=tex_asset.obj.name,
                compressed_data=CompressedDataPointer(
                    blocks=cbuf_data_blocks,
                    raw_size=cbuf_header.total_raw_size,
                    method=cbuf_header.method,
                ),
                map_type=classify_texture_type(tex_asset.obj.properties),
                format=format,
                compression_format=compression_format,
                bgr=is_bgr,
            )
            textures_by_pkg.setdefault(tex_asset.package_name, {})[tex_asset.export_index] = r_texture
            result["textures"].append(r_texture)

            if verify and _DECOMPRESS_VERIFY:
                with open(tex_asset.file, "rb") as f:
                    uasset_bytes = f.read()
                verify_compressed_buffer(cbuf_header, cbuf_data_blocks)
                decompressed = decompress_compressed_buffer(
                    uasset_bytes, cbuf_header.method, cbuf_header.total_raw_size, cbuf_data_blocks
                )
                verify_texture(tex_asset.obj, decompressed)

        return textures_by_pkg

    def _build_material_instance(
        mat_inst: UAssetInfo, textures_by_pkg: dict[str, dict[int, Texture]]
    ) -> MaterialInstance:
        r_mat_inst = MaterialInstance(
            file=mat_inst.file,
            name=mat_inst.obj.name,
            scalars={},
            vectors={},
            textures={},
            overrides={},
        )

        inst_props = mat_inst.obj.properties
        texture_mapping = mat_inst.extra

        if "BasePropertyOverrides" in inst_props:
            overrides = inst_props["BasePropertyOverrides"]["fields"]
            for k, v in overrides.items():
                val = fmt_enum(v["value_name"]) if isinstance(v, dict) and "value_name" in v else v
                r_mat_inst.overrides[k] = val

        if "ScalarParameterValues" in inst_props:
            for f in inst_props["ScalarParameterValues"]["value"]:
                p = f["fields"]
                key = p["ParameterInfo"]["fields"]["Name"]
                r_mat_inst.scalars[key] = p["ParameterValue"]

        if "VectorParameterValues" in inst_props:
            for f in inst_props["VectorParameterValues"]["value"]:
                p = f["fields"]
                key = p["ParameterInfo"]["fields"]["Name"]
                vec = p["ParameterValue"]["fields"]
                r_mat_inst.vectors[key] = (vec["R"], vec["G"], vec["B"], vec["A"])

        if "TextureParameterValues" in inst_props:
            for f in inst_props["TextureParameterValues"]["value"]:
                p = f["fields"]
                key = p["ParameterInfo"]["fields"]["Name"]
                texture_package = texture_mapping[key]

                if texture_package.startswith("/Engine"):
                    continue

                package_exports = textures_by_pkg.get(texture_package)
                if not package_exports:
                    log_warning(f"Missing texture package {texture_package!r} for param {key!r} on {mat_inst.obj.name}")
                    continue

                assert len(package_exports) == 1
                r_mat_inst.textures[key] = next(iter(package_exports.values()))

        if verify:
            verify_material_instance_constant(mat_inst.obj)

        return r_mat_inst

    def _assemble_materials(textures_by_pkg: dict[str, dict[int, Texture]]):
        if verify:
            print(clean_header("Materials"))

        assets_by_path: dict[str, dict[int, MaterialExpression]] = {}
        for node_wrapper in assets["material_nodes"]:
            expr = node_wrapper.extra
            assets_by_path.setdefault(expr.package_path, {})[expr.export_index] = expr

        material_links = link_all_materials(assets_by_path)

        parent_by_name = {
            inst.obj.name: inst.obj.properties["Parent"]["value"]["object_name"]
            for inst in assets["material_instances"]
        }

        def find_root_material(inst_name: str) -> str:
            visited: set[str] = set()
            curr = inst_name
            while curr in parent_by_name and curr not in visited:
                visited.add(curr)
                curr = parent_by_name[curr]
            return curr

        instances_by_pkg: dict[str, dict[int, MaterialInstance]] = {}
        r_instances_by_root: dict[str, list[MaterialInstance]] = defaultdict(list)

        # Build all MaterialInstances first so instances whose parent Material is outside
        # the scanned directory are still assembled and available to Models
        for mat_inst in assets["material_instances"]:
            r_mat_inst = _build_material_instance(mat_inst, textures_by_pkg)
            instances_by_pkg.setdefault(mat_inst.package_name, {})[mat_inst.export_index] = r_mat_inst
            result["material_instances"].append(r_mat_inst)

            root_name = find_root_material(mat_inst.obj.name)
            r_instances_by_root[root_name].append(r_mat_inst)

        materials_by_pkg: dict[str, dict[int, Material]] = {}

        for mat in assets["materials"]:
            mat_obj = mat.obj
            if verify:
                verify_material(mat_obj)

            editor_only_ref = mat_obj.properties.get("EditorOnlyData")
            if editor_only_ref is None:
                continue

            r_material = Material(
                file=mat.file,
                name=mat_obj.name,
                instances=r_instances_by_root[mat_obj.name],
            )

            root = assets_by_path[mat.package_name][editor_only_ref["value"]]

            materials_by_pkg.setdefault(mat.package_name, {})[mat.export_index] = r_material
            result["materials"].append(r_material)

            if verify:
                verify_material_tree(root, material_links)

        for _ in material_links:
            result["material_links"].append(MaterialNodeLink(file=None, name=None))

        return materials_by_pkg, instances_by_pkg
    
    def _assemble_models(
        meshes_by_pkg: dict[str, dict[int, Mesh]],
        materials_by_pkg: dict[str, dict[int, Material]],
        instances_by_pkg: dict[str, dict[int, MaterialInstance]],
    ):
        if verify:
            print(clean_header("Models"))

        all_mat_packages: dict[str, dict[int, Material | MaterialInstance]] = {}
        for pkg, exports in materials_by_pkg.items():
            all_mat_packages.setdefault(pkg, {}).update(exports)
        for pkg, exports in instances_by_pkg.items():
            all_mat_packages.setdefault(pkg, {}).update(exports)

        mat_by_name = {m.name: m for m in result["materials"]}
        inst_by_name = {mi.name: mi for mi in result["material_instances"]}

        for model in assets["models"]:
            lods, material_mapping = model.extra
            r_model = Model(
                file=model.file,
                name=model.obj.name,
                lods=[],
                materials={},
            )

            if any(l["static_mesh_description_bulk_data"] is None for l in lods):
                log_warning("static mesh is unusable")
            else:
                package_exports = meshes_by_pkg.get(model.package_name)
                for l in lods:
                    r_model.lods.append(package_exports[l["static_mesh_description_bulk_data"]])

            for slot_name, mat_ref in material_mapping.items():
                if not mat_ref or (isinstance(mat_ref, str) and mat_ref.startswith("/Engine")):
                    r_model.materials[slot_name] = None
                    continue

                if isinstance(mat_ref, str):
                    pkg_exports = all_mat_packages.get(mat_ref)
                    if pkg_exports:
                        resolved = next(iter(pkg_exports.values()))
                    else:
                        short_name = mat_ref.rsplit("/", 1)[-1].split(".")[-1]
                        resolved = inst_by_name.get(short_name) or mat_by_name.get(short_name)
                    r_model.materials[slot_name] = resolved

                elif isinstance(mat_ref, tuple):
                    pkg, exp_idx = mat_ref
                    r_model.materials[slot_name] = all_mat_packages.get(pkg, {}).get(exp_idx)

            result["models"].append(r_model)

            if verify:
                verify_static_mesh(model.obj, lods)

    meshes_by_pkg = _assemble_meshes()
    textures_by_pkg = _assemble_textures()
    materials_by_pkg, instances_by_pkg = _assemble_materials(textures_by_pkg)
    _assemble_models(meshes_by_pkg, materials_by_pkg, instances_by_pkg)

    return result