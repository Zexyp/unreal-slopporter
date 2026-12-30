from dataclasses import dataclass
from typing import Any

@dataclass
class UAssetInfo:
    uasset_path: str = None
    package: str = None
    export_index: int = None
    source_object = None
    extra_data: Any = None

    """
    file: str = None
    package_name: str = None
    export_index: str = None
    obj: Any = None
    extra: Any = None
    """

    def __init__(self, uasset_path, package, export_index):
        self.uasset_path = uasset_path
        self.package = package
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

@dataclass
class Mesh(CompressedAssetInfo):
    @dataclass
    class MeshElementContainer:
        elements: list = None
        attributes: dict[str, list] = None
    elements: dict[str, MeshElementContainer] = None

@dataclass
class Texture(CompressedAssetInfo):
    map_type: str = None
    source = None

@dataclass
class MaterialInstance(AssetInfo):
    scalars: dict[str, float] = None
    vectors: dict[str, tuple] = None
    textures: dict[str, Texture] = None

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
