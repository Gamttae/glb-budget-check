"""Load .glb/.gltf assets and compute geometry, texture and animation statistics."""

from __future__ import annotations

import base64
import json
import struct
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, unquote_to_bytes

from .glb import GlbError, parse_glb
from .images import ImageInfo, image_info

COMPONENT_FLOAT = 5126
MODE_TRIANGLES = 4
MODE_TRIANGLE_STRIP = 5
MODE_TRIANGLE_FAN = 6


class AssetError(Exception):
    """Raised when a glTF document is structurally unusable."""


@dataclass
class ImageRef:
    index: int
    name: str
    format: str | None
    width: int | None
    height: int | None
    bytes: int
    source: str

    @property
    def resolution(self) -> int:
        if self.width is None or self.height is None:
            return 0
        return max(self.width, self.height)

    def as_dict(self) -> dict:
        return {
            "index": self.index,
            "name": self.name,
            "format": self.format,
            "width": self.width,
            "height": self.height,
            "bytes": self.bytes,
            "source": self.source,
        }


@dataclass
class AssetStats:
    path: str
    kind: str
    bytes: int = 0
    total_bytes: int = 0
    meshes: int = 0
    primitives: int = 0
    draw_calls: int = 0
    vertices: int = 0
    triangles: int = 0
    materials: int = 0
    textures: int = 0
    images: list[ImageRef] = field(default_factory=list)
    animations: int = 0
    skins: int = 0
    bones: int = 0
    bbox_min: tuple | None = None
    bbox_max: tuple | None = None
    nodes: int = 0
    generator: str = ""
    extensions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def max_texture_res(self) -> int:
        return max((image.resolution for image in self.images), default=0)

    @property
    def largest_image(self) -> ImageRef | None:
        if not self.images:
            return None
        return max(self.images, key=lambda image: (image.bytes, image.resolution))

    def as_dict(self) -> dict:
        return {
            "path": self.path,
            "kind": self.kind,
            "bytes": self.bytes,
            "total_bytes": self.total_bytes,
            "meshes": self.meshes,
            "primitives": self.primitives,
            "draw_calls": self.draw_calls,
            "vertices": self.vertices,
            "triangles": self.triangles,
            "materials": self.materials,
            "textures": self.textures,
            "images": [image.as_dict() for image in self.images],
            "max_texture_res": self.max_texture_res,
            "animations": self.animations,
            "skins": self.skins,
            "bones": self.bones,
            "bbox_min": list(self.bbox_min) if self.bbox_min else None,
            "bbox_max": list(self.bbox_max) if self.bbox_max else None,
            "nodes": self.nodes,
            "generator": self.generator,
            "extensions": list(self.extensions),
            "warnings": list(self.warnings),
        }


@dataclass
class Asset:
    path: str
    kind: str
    doc: dict
    bin_bytes: bytes | None
    file_bytes: int
    base_dir: Path
    warnings: list[str] = field(default_factory=list)
    _buffer_cache: dict = field(default_factory=dict)

    def _safe_file(self, uri: str) -> bytes | None:
        try:
            candidate = (self.base_dir / unquote(uri)).resolve()
            candidate.relative_to(self.base_dir.resolve())
        except (ValueError, OSError):
            self.warnings.append(f"refused to read uri outside the asset folder: {uri}")
            return None
        try:
            return candidate.read_bytes()
        except OSError:
            self.warnings.append(f"external file not found: {uri}")
            return None

    def external_file_size(self, uri: str) -> int:
        try:
            candidate = (self.base_dir / unquote(uri)).resolve()
            candidate.relative_to(self.base_dir.resolve())
            return candidate.stat().st_size
        except (ValueError, OSError):
            return 0

    def resolve_buffer(self, index: int) -> bytes | None:
        if index in self._buffer_cache:
            return self._buffer_cache[index]
        buffers = self.doc.get("buffers")
        if not isinstance(buffers, list) or not (0 <= index < len(buffers)):
            raise AssetError(f"buffer {index} does not exist")
        buffer = buffers[index]
        if not isinstance(buffer, dict):
            raise AssetError(f"buffer {index} is not an object")
        uri = buffer.get("uri")
        data: bytes | None
        if uri is None:
            data = self.bin_bytes
            if data is None:
                self.warnings.append(f"buffer {index} has no uri and the file has no BIN chunk")
        elif isinstance(uri, str) and uri.startswith("data:"):
            data = _decode_data_uri(uri)
            if data is None:
                self.warnings.append(f"buffer {index} has an undecodable data URI")
        elif isinstance(uri, str):
            data = self._safe_file(uri)
        else:
            data = None
            self.warnings.append(f"buffer {index} uri is not a string")
        self._buffer_cache[index] = data
        return data


def _decode_data_uri(uri: str) -> bytes | None:
    header, _, payload = uri.partition(",")
    if not header.startswith("data:"):
        return None
    try:
        if ";base64" in header:
            return base64.b64decode(payload, validate=False)
        return unquote_to_bytes(payload)
    except (ValueError, TypeError):
        return None


def _validate_document(doc: dict) -> None:
    asset = doc.get("asset")
    if not isinstance(asset, dict) or not isinstance(asset.get("version"), str):
        raise AssetError("glTF JSON has no string asset.version")
    for key in ("meshes", "materials", "textures", "images", "animations", "skins", "nodes"):
        if key in doc and not isinstance(doc[key], list):
            raise AssetError(f'"{key}" must be a list')


def load_asset(path: str | Path) -> Asset:
    target = Path(path)
    if not target.exists():
        raise AssetError(f"asset not found: {target}")
    if target.is_dir():
        raise AssetError(f"asset path is a directory: {target}")
    try:
        data = target.read_bytes()
    except OSError as exc:
        raise AssetError(f"{target}: {exc.strerror or exc}") from exc

    if target.suffix.lower() == ".glb" or data[:4] == b"glTF":
        try:
            glb = parse_glb(data)
        except GlbError as exc:
            raise AssetError(str(exc)) from exc
        doc = glb.json_document()
        _validate_document(doc)
        return Asset(
            path=str(target),
            kind="glb",
            doc=doc,
            bin_bytes=glb.bin_bytes,
            file_bytes=len(data),
            base_dir=target.parent,
            warnings=list(glb.warnings),
        )

    if target.suffix.lower() not in (".gltf", ".glb"):
        raise AssetError(f"unsupported file type {target.suffix!r}; expected .glb or .gltf")
    try:
        text = data.decode("utf-8-sig")
        doc = json.loads(text)
    except UnicodeDecodeError as exc:
        raise AssetError(f"{target}: not valid UTF-8 ({exc.reason})") from exc
    except json.JSONDecodeError as exc:
        raise AssetError(f"{target}: not valid JSON ({exc.msg} at line {exc.lineno})") from exc
    if not isinstance(doc, dict):
        raise AssetError("glTF JSON root must be an object")
    _validate_document(doc)
    return Asset(
        path=str(target),
        kind="gltf",
        doc=doc,
        bin_bytes=None,
        file_bytes=len(data),
        base_dir=target.parent,
    )


def _accessors(asset: Asset) -> list:
    accessors = asset.doc.get("accessors", [])
    if not isinstance(accessors, list):
        raise AssetError('"accessors" must be a list')
    return accessors


def _accessor(asset: Asset, index: object, context: str) -> dict:
    accessors = _accessors(asset)
    if not isinstance(index, int) or isinstance(index, bool) or not (0 <= index < len(accessors)):
        raise AssetError(f"{context} references accessor {index!r}, which does not exist")
    accessor = accessors[index]
    if not isinstance(accessor, dict):
        raise AssetError(f"accessor {index} is not an object")
    count = accessor.get("count")
    if not isinstance(count, int) or count < 0:
        raise AssetError(f"accessor {index} has no valid count")
    return accessor


def _triangle_count(mode: int, count: int) -> int:
    if count <= 0:
        return 0
    if mode == MODE_TRIANGLES:
        return count // 3
    if mode in (MODE_TRIANGLE_STRIP, MODE_TRIANGLE_FAN):
        return max(0, count - 2)
    return 0


def _write_vec3(accessor: dict) -> list[tuple]:
    values = accessor.get("min"), accessor.get("max")
    if all(isinstance(v, list) and len(v) == 3 for v in values):
        return [tuple(float(x) for x in values[0]), tuple(float(x) for x in values[1])]
    return []


def _read_position_bounds(asset: Asset, accessor: dict, label: str) -> tuple | None:
    if accessor.get("type") != "VEC3":
        asset.warnings.append(f"{label}: POSITION accessor is not VEC3, bounds skipped")
        return None
    if accessor.get("componentType") != COMPONENT_FLOAT:
        asset.warnings.append(f"{label}: non-float POSITION accessor, bounds skipped")
        return None
    view_index = accessor.get("bufferView")
    views = asset.doc.get("bufferViews", [])
    if (
        not isinstance(view_index, int)
        or not isinstance(views, list)
        or not (0 <= view_index < len(views))
    ):
        asset.warnings.append(f"{label}: POSITION has no usable bufferView, bounds skipped")
        return None
    view = views[view_index]
    if not isinstance(view, dict):
        asset.warnings.append(f"{label}: bufferView {view_index} is not an object")
        return None
    buffer_index = view.get("buffer", 0)
    data = asset.resolve_buffer(buffer_index)
    if data is None:
        asset.warnings.append(f"{label}: buffer data unavailable, bounds skipped")
        return None
    base = int(view.get("byteOffset", 0)) + int(accessor.get("byteOffset", 0))
    stride = int(view.get("byteStride", 12))
    count = int(accessor["count"])
    if count == 0:
        return None
    needed = base + stride * (count - 1) + 12
    if base < 0 or stride < 12 or needed > len(data):
        asset.warnings.append(f"{label}: POSITION data runs past its buffer, bounds skipped")
        return None
    lo = [float("inf")] * 3
    hi = [float("-inf")] * 3
    for i in range(count):
        x, y, z = struct.unpack_from("<3f", data, base + stride * i)
        for axis, value in enumerate((x, y, z)):
            lo[axis] = min(lo[axis], value)
            hi[axis] = max(hi[axis], value)
    return tuple(lo), tuple(hi)


def _scene_node_indices(doc: dict) -> list[int] | None:
    nodes = doc.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        return None
    scenes = doc.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        return list(range(len(nodes)))
    scene_index = doc.get("scene", 0)
    if not isinstance(scene_index, int) or not (0 <= scene_index < len(scenes)):
        scene_index = 0
    scene = scenes[scene_index]
    if not isinstance(scene, dict):
        return list(range(len(nodes)))
    roots = scene.get("nodes", [])
    if not isinstance(roots, list):
        return list(range(len(nodes)))
    seen: set[int] = set()
    stack = [index for index in roots if isinstance(index, int)]
    while stack:
        index = stack.pop()
        if index in seen or not (0 <= index < len(nodes)):
            continue
        seen.add(index)
        node = nodes[index]
        if isinstance(node, dict) and isinstance(node.get("children"), list):
            stack.extend(child for child in node["children"] if isinstance(child, int))
    return sorted(seen)


def _mesh_primitive_count(doc: dict, mesh_index: object, context: str) -> int:
    meshes = doc.get("meshes", [])
    if (
        not isinstance(mesh_index, int)
        or not isinstance(meshes, list)
        or not (0 <= mesh_index < len(meshes))
    ):
        raise AssetError(f"{context} references mesh {mesh_index!r}, which does not exist")
    mesh = meshes[mesh_index]
    if not isinstance(mesh, dict):
        raise AssetError(f"mesh {mesh_index} is not an object")
    primitives = mesh.get("primitives", [])
    if not isinstance(primitives, list):
        raise AssetError(f"mesh {mesh_index}.primitives must be a list")
    return len(primitives)


def _count_list(doc: dict, key: str) -> int:
    value = doc.get(key, [])
    return len(value) if isinstance(value, list) else 0


def _collect_images(asset: Asset) -> list[ImageRef]:
    doc = asset.doc
    images = doc.get("images", [])
    if not isinstance(images, list):
        raise AssetError('"images" must be a list')
    views = doc.get("bufferViews", [])
    refs: list[ImageRef] = []
    for index, image in enumerate(images):
        if not isinstance(image, dict):
            asset.warnings.append(f"image {index} is not an object")
            continue
        name = image.get("name") if isinstance(image.get("name"), str) else f"image{index}"
        data: bytes | None = None
        source = "unresolved"
        if "bufferView" in image:
            view_index = image["bufferView"]
            if (
                not isinstance(view_index, int)
                or not isinstance(views, list)
                or not (0 <= view_index < len(views))
            ):
                asset.warnings.append(f"{name}: bufferView {view_index!r} does not exist")
            else:
                view = views[view_index]
                if isinstance(view, dict):
                    buffer_index = view.get("buffer", 0)
                    raw = asset.resolve_buffer(buffer_index)
                    start = int(view.get("byteOffset", 0))
                    length = int(view.get("byteLength", 0))
                    if raw is not None and 0 <= start and length <= len(raw) - start:
                        data = raw[start : start + length]
                        source = "buffer"
                    elif raw is not None:
                        asset.warnings.append(f"{name}: image bytes run past the buffer")
        elif isinstance(image.get("uri"), str):
            uri = image["uri"]
            if uri.startswith("data:"):
                data = _decode_data_uri(uri)
                source = "data-uri"
            else:
                data = asset._safe_file(uri)
                source = "file"
        else:
            asset.warnings.append(f"{name}: image has neither bufferView nor uri")
        if data is None:
            refs.append(ImageRef(index, name, image.get("mimeType"), None, None, 0, source))
            continue
        info: ImageInfo = image_info(data)
        mime = image.get("mimeType") if isinstance(image.get("mimeType"), str) else None
        fmt = info.format or mime
        if info.format is None:
            asset.warnings.append(
                f"{name}: unrecognised image header; size counted, resolution not"
            )
        refs.append(
            ImageRef(
                index=index,
                name=name,
                format=fmt,
                width=info.width,
                height=info.height,
                bytes=len(data),
                source=source,
            )
        )
    return refs


def _check_basisu(asset: Asset, refs: list[ImageRef]) -> None:
    """Follow ``texture.extensions.KHR_texture_basisu.source`` to its KTX2 image.

    Every entry of ``images[]`` is already measured, but the extension is where a glTF
    texture actually points at a KTX2/Basis file.  Checking it here catches a stale or
    mistyped source index, and a basisu texture that points at a PNG/JPEG (invalid: the
    extension is defined for KTX2 only).
    """
    textures = asset.doc.get("textures", [])
    if not isinstance(textures, list):
        return
    by_index = {ref.index: ref for ref in refs}
    for texture_index, texture in enumerate(textures):
        if not isinstance(texture, dict):
            continue
        extensions = texture.get("extensions")
        if not isinstance(extensions, dict):
            continue
        basisu = extensions.get("KHR_texture_basisu")
        if basisu is None:
            continue
        label = f"texture {texture_index}"
        if not isinstance(basisu, dict):
            asset.warnings.append(f"{label}: KHR_texture_basisu is not an object")
            continue
        source = basisu.get("source")
        if not isinstance(source, int) or isinstance(source, bool) or source not in by_index:
            asset.warnings.append(
                f"{label}: KHR_texture_basisu.source {source!r} does not reference an image"
            )
            continue
        ref = by_index[source]
        if ref.format != "ktx2":
            asset.warnings.append(
                f"{label}: KHR_texture_basisu points to image {source} "
                f"({ref.format or 'unknown'}), which is not KTX2"
            )


def _total_bytes(asset: Asset) -> int:
    total = asset.file_bytes
    seen: set[str] = set()
    for key in ("buffers", "images"):
        items = asset.doc.get(key, [])
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            uri = item.get("uri")
            if not isinstance(uri, str) or uri.startswith("data:"):
                continue
            try:
                resolved_path = (asset.base_dir / unquote(uri)).resolve()
                resolved_path.relative_to(asset.base_dir.resolve())
            except (ValueError, OSError):
                continue
            resolved = str(resolved_path)
            if resolved in seen:
                continue
            seen.add(resolved)
            total += asset.external_file_size(uri)
    return total


def analyze_asset(path: str | Path) -> AssetStats:
    asset = load_asset(path)
    doc = asset.doc
    stats = AssetStats(
        path=asset.path,
        kind=asset.kind,
        bytes=asset.file_bytes,
        total_bytes=_total_bytes(asset),
        nodes=len(doc.get("nodes", [])) if isinstance(doc.get("nodes", []), list) else 0,
        extensions=[e for e in doc.get("extensionsUsed", []) if isinstance(e, str)]
        if isinstance(doc.get("extensionsUsed", []), list)
        else [],
    )
    asset_info = doc.get("asset", {})
    if isinstance(asset_info.get("generator"), str):
        stats.generator = asset_info["generator"]

    meshes = doc.get("meshes", [])
    if not isinstance(meshes, list):
        raise AssetError('"meshes" must be a list')
    stats.meshes = len(meshes)

    bbox_min: list[float] | None = None
    bbox_max: list[float] | None = None
    compressed = bool(
        isinstance(doc.get("extensionsRequired"), list)
        and any(
            name in ("KHR_draco_mesh_compression", "EXT_meshopt_compression")
            for name in doc["extensionsRequired"]
        )
    )

    for mesh_index, mesh in enumerate(meshes):
        if not isinstance(mesh, dict):
            raise AssetError(f"mesh {mesh_index} is not an object")
        primitives = mesh.get("primitives", [])
        if not isinstance(primitives, list):
            raise AssetError(f"mesh {mesh_index}.primitives must be a list")
        stats.primitives += len(primitives)
        for prim_index, primitive in enumerate(primitives):
            label = f"mesh[{mesh_index}].primitives[{prim_index}]"
            if not isinstance(primitive, dict):
                raise AssetError(f"{label} is not an object")
            attributes = primitive.get("attributes")
            if not isinstance(attributes, dict):
                raise AssetError(f"{label} has no attributes object")
            position_index = attributes.get("POSITION")
            position_count = 0
            if position_index is not None:
                accessor = _accessor(asset, position_index, f"{label}.attributes.POSITION")
                position_count = accessor["count"]
                stats.vertices += position_count
                bounds = _write_vec3(accessor)
                if not bounds and not compressed:
                    read = _read_position_bounds(asset, accessor, label)
                    if read is not None:
                        bounds = [read[0], read[1]]
                if bounds:
                    lo, hi = bounds
                    bbox_min = (
                        [min(a, b) for a, b in zip(bbox_min or lo, lo)] if bbox_min else list(lo)
                    )
                    bbox_max = (
                        [max(a, b) for a, b in zip(bbox_max or hi, hi)] if bbox_max else list(hi)
                    )
            indices_index = primitive.get("indices")
            element_count = position_count
            if indices_index is not None:
                element_count = _accessor(asset, indices_index, f"{label}.indices")["count"]
            mode = primitive.get("mode", MODE_TRIANGLES)
            if not isinstance(mode, int):
                raise AssetError(f"{label}.mode must be an integer")
            stats.triangles += _triangle_count(mode, element_count)

    scene_nodes = _scene_node_indices(doc)
    if scene_nodes is None:
        stats.draw_calls = stats.primitives
    else:
        nodes = doc.get("nodes", [])
        for node_index in scene_nodes:
            node = nodes[node_index]
            if isinstance(node, dict) and "mesh" in node:
                stats.draw_calls += _mesh_primitive_count(
                    doc, node["mesh"], f"node[{node_index}].mesh"
                )

    stats.materials = _count_list(doc, "materials")
    stats.textures = _count_list(doc, "textures")
    stats.images = _collect_images(asset)
    _check_basisu(asset, stats.images)
    stats.animations = _count_list(doc, "animations")

    skins = doc.get("skins", []) if isinstance(doc.get("skins", []), list) else []
    stats.skins = len(skins)
    for skin_index, skin in enumerate(skins):
        if not isinstance(skin, dict):
            raise AssetError(f"skin {skin_index} is not an object")
        joints = skin.get("joints", [])
        if not isinstance(joints, list):
            raise AssetError(f"skin {skin_index}.joints must be a list")
        stats.bones = max(stats.bones, len(joints))

    if bbox_min is not None and bbox_max is not None:
        stats.bbox_min = tuple(round(value, 4) for value in bbox_min)
        stats.bbox_max = tuple(round(value, 4) for value in bbox_max)

    stats.warnings = list(dict.fromkeys(asset.warnings))
    return stats
