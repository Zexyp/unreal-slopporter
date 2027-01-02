from dataclasses import dataclass
from typing import Any

from .tools import decompress_compressed_buffer
from .unreal.structs import parse_mesh_description

@dataclass
class UAssetInfo:
    file: str = None
    package_name: str = None
    export_index: str = None
    obj: Any = None
    extra: Any = None

    def __init__(self, uasset_path, package, export_index):
        self.file = uasset_path
        self.package_name = package
        self.export_index = export_index

@dataclass
class AssetInfo:
    file: str = None
    name: str = None

@dataclass
class CompressedDataPointer:
    blocks: list[tuple[int, int, int]] = None
    raw_size: int = None
    method: int = None

@dataclass
class CompressedAssetInfo(AssetInfo):
    compressed_data: CompressedDataPointer = None

    def unpack(self):
        with open(self.file, "rb") as f:
            uasset_bytes = f.read()

        raw_bytes = decompress_compressed_buffer(uasset_bytes, self.compressed_data.method, self.compressed_data.raw_size, self.compressed_data.blocks)
        self._on_unpacked(raw_bytes)

    def _on_unpacked(self, raw_bytes: bytes):
        raise NotImplementedError

@dataclass
class Mesh(CompressedAssetInfo):
    @dataclass
    class ElementContainer:
        elements: list = None
        attributes: dict[str, list] = None
    element_types: dict[str, ElementContainer] = None

    def _on_unpacked(self, raw_bytes: bytes):
        (md, offset) = parse_mesh_description(raw_bytes)
        self.elements = {}
        for element_type_key, element_containers in md.element_types.items():
            el_contos = []
            for container in element_containers:
                cont = Mesh.ElementContainer()
                cont.attributes = {}
                for k, v in container.attributes.items():
                    cont.attributes[k] = v.channels
                cont.elements = container.elements
                el_contos.append(cont)
            self.elements[element_type_key] = el_contos

@dataclass
class Texture(CompressedAssetInfo):
    map_type: str = None
    format: str = None
    compression_format: str = None
    bgr: bool = False
    source = None

    def _on_unpacked(self, raw_bytes: bytes):
        self.source = raw_bytes

@dataclass
class MaterialInstance(AssetInfo):
    scalars: dict[str, float] = None
    vectors: dict[str, tuple] = None
    textures: dict[str, Texture] = None
    overrides: dict[str, Any] = None

@dataclass
class MaterialNode(AssetInfo):
    inputs: list[str] = None
    outputs: list[str] = None

@dataclass
class MaterialNodeLink(AssetInfo):
    node_from: MaterialNode = None
    node_to: MaterialNode = None
    name_from: str = None
    name_to: str = None

@dataclass
class Material(AssetInfo):
    nodes: list[MaterialNode] = None
    instances: list[MaterialInstance] = None

@dataclass
class Model(AssetInfo):
    lods: list[Mesh] = None
    materials: list[Material] = None
