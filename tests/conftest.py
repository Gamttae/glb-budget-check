from __future__ import annotations

import base64
import json
import struct
from pathlib import Path

import pytest


def pack_floats(values: list[float]) -> bytes:
    return b"".join(struct.pack("<f", value) for value in values)


def make_png(width: int, height: int) -> bytes:
    ihdr = struct.pack(">II", width, height) + b"\x08\x06\x00\x00\x00"
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr + b"\x00\x00\x00\x00"


def make_jpeg(width: int, height: int) -> bytes:
    sof = b"\xff\xc0" + struct.pack(">H", 17) + b"\x08" + struct.pack(">HH", height, width)
    sof += b"\x03" + b"\x01\x11\x00" + b"\x02\x11\x00" + b"\x03\x11\x00"
    return b"\xff\xd8" + sof + b"\xff\xd9"


def make_webp_vp8x(width: int, height: int) -> bytes:
    payload = (
        b"\x00\x00\x00\x00" + (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
    )
    chunk = b"VP8X" + struct.pack("<I", len(payload)) + payload
    return b"RIFF" + struct.pack("<I", 4 + len(chunk)) + b"WEBP" + chunk


def make_webp_lossless(width: int, height: int) -> bytes:
    width_bits = width - 1
    height_bits = height - 1
    b1 = width_bits & 0xFF
    b2 = ((width_bits >> 8) & 0x3F) | ((height_bits & 0x03) << 6)
    b3 = (height_bits >> 2) & 0xFF
    b4 = (height_bits >> 10) & 0x0F
    payload = b"\x2f" + bytes([b1, b2, b3, b4])
    chunk = b"VP8L" + struct.pack("<I", len(payload)) + payload
    return b"RIFF" + struct.pack("<I", 4 + len(chunk)) + b"WEBP" + chunk


KTX2_MAGIC = b"\xabKTX 20\xbb\r\n\x1a\n"
KTX1_MAGIC = b"\xabKTX 11\xbb\r\n\x1a\n"


def make_ktx2(
    width: int,
    height: int,
    *,
    depth: int = 0,
    level_count: int = 1,
    vk_format: int = 37,
    supercompression: int = 0,
) -> bytes:
    """Minimal 80-byte KTX2 header (vkFormat 37 = VK_FORMAT_R8G8B8A8_SRGB)."""
    header = bytearray(80)
    header[0:12] = KTX2_MAGIC
    struct.pack_into("<I", header, 12, vk_format)
    struct.pack_into("<I", header, 16, 1)
    struct.pack_into("<I", header, 20, width)
    struct.pack_into("<I", header, 24, height)
    struct.pack_into("<I", header, 28, depth)
    struct.pack_into("<I", header, 32, 0)
    struct.pack_into("<I", header, 36, 1)
    struct.pack_into("<I", header, 40, level_count)
    struct.pack_into("<I", header, 44, supercompression)
    return bytes(header)


def make_ktx1(width: int, height: int) -> bytes:
    """Minimal 64-byte KTX1 header."""
    header = bytearray(64)
    header[0:12] = KTX1_MAGIC
    struct.pack_into("<I", header, 12, 0x04030201)
    struct.pack_into("<I", header, 36, width)
    struct.pack_into("<I", header, 40, height)
    return bytes(header)


def make_webp_lossy(width: int, height: int) -> bytes:
    payload = b"\x00\x00\x00" + b"\x9d\x01\x2a" + struct.pack("<HH", width, height)
    chunk = b"VP8 " + struct.pack("<I", len(payload)) + payload
    return b"RIFF" + struct.pack("<I", 4 + len(chunk)) + b"WEBP" + chunk


def geometry_doc(
    *,
    vertices: int = 3,
    indices: int | None = 3,
    mode: int = 4,
    minmax: bool = True,
    mesh_count: int = 1,
    node_instances: int = 1,
    image_data: bytes | None = None,
    image_mime: str = "image/png",
    animations: int = 0,
    skin_joints: int = 0,
    material_count: int = 1,
    unreachable_nodes: int = 0,
    scenes: int = 1,
) -> tuple[dict, bytes]:
    positions = pack_floats(
        [coordinate for i in range(vertices) for coordinate in (float(i), float(i) + 1.0, 0.0)]
    )
    index_bytes = b""
    if indices is not None:
        index_bytes = b"".join(struct.pack("<H", i % vertices) for i in range(indices))
        if len(index_bytes) % 4:
            index_bytes += b"\x00" * (4 - len(index_bytes) % 4)

    buffer_views = [{"buffer": 0, "byteOffset": 0, "byteLength": len(positions)}]
    accessors = [
        {
            "bufferView": 0,
            "componentType": 5126,
            "count": vertices,
            "type": "VEC3",
        }
    ]
    if minmax:
        accessors[0]["min"] = [0.0, 1.0, 0.0]
        accessors[0]["max"] = [float(vertices - 1), float(vertices), 0.0]
    offset = len(positions)
    primitive = {"attributes": {"POSITION": 0}, "mode": mode}
    if indices is not None:
        buffer_views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(index_bytes)})
        accessors.append(
            {
                "bufferView": 1,
                "componentType": 5123,
                "count": indices,
                "type": "SCALAR",
            }
        )
        primitive["indices"] = 1
    primitive["material"] = 0
    bin_parts = [positions, index_bytes]

    image_view = None
    if image_data is not None:
        image_view = len(buffer_views)
        buffer_views.append(
            {
                "buffer": 0,
                "byteOffset": len(b"".join(bin_parts)),
                "byteLength": len(image_data),
            }
        )
        bin_parts.append(image_data)

    meshes = [{"primitives": [dict(primitive)]} for _ in range(mesh_count)]
    nodes = [{"mesh": i % mesh_count} for i in range(node_instances)]
    nodes += [{"mesh": 0} for _ in range(unreachable_nodes)]
    doc = {
        "asset": {"version": "2.0", "generator": "fixture-gen"},
        "buffers": [{"byteLength": 0}],
        "bufferViews": buffer_views,
        "accessors": accessors,
        "meshes": meshes,
        "nodes": nodes,
        "scenes": [{"nodes": list(range(node_instances))}],
        "scene": 0,
        "materials": [{"name": f"mat{i}"} for i in range(material_count)],
    }
    if scenes > 1:
        doc["scenes"] = [{"nodes": list(range(node_instances))}] + [
            {"nodes": []} for _ in range(scenes - 1)
        ]
    if image_data is not None:
        doc["images"] = [{"bufferView": image_view, "mimeType": image_mime}]
        doc["textures"] = [{"source": 0}]
    if animations:
        doc["animations"] = [{"channels": [], "samplers": []} for _ in range(animations)]
    if skin_joints:
        doc["skins"] = [{"joints": list(range(skin_joints))}]
        nodes[0]["skin"] = 0
    binary = b"".join(bin_parts)
    doc["buffers"][0]["byteLength"] = len(binary)
    if len(binary) % 4:
        binary += b"\x00" * (4 - len(binary) % 4)
        doc["buffers"][0]["byteLength"] = len(binary)
    return doc, binary


def build_glb(doc: dict, binary: bytes = b"", *, pad_json: bytes = b" ") -> bytes:
    json_bytes = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    if len(json_bytes) % 4:
        json_bytes += pad_json * (4 - len(json_bytes) % 4)
    chunks = [(0x4E4F534A, json_bytes)]
    if binary:
        bin_bytes = binary + b"\x00" * ((4 - len(binary) % 4) % 4)
        chunks.append((0x004E4942, bin_bytes))
    total = 12 + sum(8 + len(data) for _, data in chunks)
    out = bytearray(struct.pack("<4sII", b"glTF", 2, total))
    for chunk_type, data in chunks:
        out += struct.pack("<II", len(data), chunk_type) + data
    return bytes(out)


def write_glb(path: Path, doc: dict, binary: bytes = b"") -> Path:
    path.write_bytes(build_glb(doc, binary))
    return path


def write_gltf(path: Path, doc: dict, binary: bytes = b"", *, external: bool = True) -> Path:
    doc = json.loads(json.dumps(doc))
    if external:
        buffer_path = path.with_name("geometry.bin")
        buffer_path.write_bytes(binary)
        doc["buffers"][0]["uri"] = buffer_path.name
    else:
        doc["buffers"][0]["uri"] = "data:application/octet-stream;base64," + base64.b64encode(
            binary
        ).decode("ascii")
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


@pytest.fixture
def simple_glb(tmp_path) -> Path:
    doc, binary = geometry_doc()
    return write_glb(tmp_path / "triangle.glb", doc, binary)


@pytest.fixture
def simple_gltf(tmp_path) -> Path:
    doc, binary = geometry_doc()
    return write_gltf(tmp_path / "triangle.gltf", doc, binary)
