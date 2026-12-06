from __future__ import annotations

import json
import struct

import pytest

from glb_budget_check.glb import CHUNK_BIN, CHUNK_JSON, GlbError, parse_glb

from .conftest import build_glb, geometry_doc


def test_parse_basic_glb():
    doc, binary = geometry_doc()
    glb = parse_glb(build_glb(doc, binary))
    assert glb.version == 2
    assert [chunk.kind for chunk in glb.chunks] == ["JSON", "BIN"]
    assert glb.bin_bytes is not None


def test_json_document_round_trip():
    doc, binary = geometry_doc()
    glb = parse_glb(build_glb(doc, binary))
    assert glb.json_document()["asset"]["generator"] == "fixture-gen"


def test_json_only_glb():
    doc, _ = geometry_doc()
    glb = parse_glb(build_glb(doc))
    assert glb.bin_bytes is None
    assert [chunk.kind for chunk in glb.chunks] == ["JSON"]


def test_json_chunk_padded_with_spaces():
    doc, _ = geometry_doc()
    data = build_glb(doc, b"", pad_json=b" ")
    assert parse_glb(data).json_document()["asset"]["version"] == "2.0"


def test_json_chunk_padded_with_nulls():
    doc, _ = geometry_doc()
    glb = parse_glb(build_glb(doc, pad_json=b"\x00"))
    assert glb.json_document()["asset"]["version"] == "2.0"


def test_chunk_kinds():
    doc, binary = geometry_doc()
    glb = parse_glb(build_glb(doc, binary))
    assert glb.chunks[0].type == CHUNK_JSON
    assert glb.chunks[1].type == CHUNK_BIN


def test_unknown_chunk_type_is_kept():
    doc, _ = geometry_doc()
    json_bytes = json.dumps(doc).encode()
    json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)
    chunk = struct.pack("<II", 4, 0x12345678) + b"abcd"
    total = 12 + 8 + len(json_bytes) + len(chunk)
    data = struct.pack("<4sII", b"glTF", 2, total)
    data += struct.pack("<II", len(json_bytes), CHUNK_JSON) + json_bytes + chunk
    parsed = parse_glb(data)
    assert parsed.chunks[-1].kind == "0x12345678"


def test_too_short():
    with pytest.raises(GlbError, match="shorter than"):
        parse_glb(b"glTF")


def test_bad_magic():
    doc, _ = geometry_doc()
    data = bytearray(build_glb(doc))
    data[0:4] = b"GLTF"
    with pytest.raises(GlbError, match="not a GLB"):
        parse_glb(bytes(data))


def test_bad_version():
    doc, _ = geometry_doc()
    data = bytearray(build_glb(doc))
    struct.pack_into("<I", data, 4, 1)
    with pytest.raises(GlbError, match="version 1"):
        parse_glb(bytes(data))


def test_declared_length_too_large():
    doc, _ = geometry_doc()
    data = bytearray(build_glb(doc))
    struct.pack_into("<I", data, 8, len(data) + 10)
    with pytest.raises(GlbError, match="truncated"):
        parse_glb(bytes(data))


def test_trailing_bytes_warn():
    doc, _ = geometry_doc()
    data = build_glb(doc) + b"junk"
    glb = parse_glb(data)
    assert any("trailing" in warning for warning in glb.warnings)


def test_truncated_chunk_header():
    doc, _ = geometry_doc()
    data = build_glb(doc)
    broken = data[:-8]
    with pytest.raises(GlbError):
        parse_glb(broken)


def test_chunk_length_past_end():
    doc, binary = geometry_doc()
    data = bytearray(build_glb(doc, binary))
    struct.pack_into("<I", data, 12, len(data))
    with pytest.raises(GlbError, match="past the end"):
        parse_glb(bytes(data))


def test_missing_json_chunk():
    header = struct.pack("<4sII", b"glTF", 2, 12)
    with pytest.raises(GlbError, match="no JSON chunk"):
        parse_glb(header)


def test_first_chunk_must_be_json():
    doc, binary = geometry_doc()
    data = build_glb(doc, binary)
    json_len = struct.unpack_from("<I", data, 12)[0]
    json_chunk = data[12 : 20 + json_len]
    bin_chunk = data[20 + json_len :]
    swapped = struct.pack("<4sII", b"glTF", 2, len(data)) + bin_chunk + json_chunk
    with pytest.raises(GlbError, match="first GLB chunk"):
        parse_glb(swapped)


def test_two_json_chunks():
    doc, _ = geometry_doc()
    one = build_glb(doc)
    json_len = struct.unpack_from("<I", one, 12)[0]
    chunk = one[12 : 20 + json_len]
    total = 12 + len(chunk) * 2
    data = struct.pack("<4sII", b"glTF", 2, total) + chunk + chunk
    with pytest.raises(GlbError, match="more than one JSON"):
        parse_glb(data)


def test_invalid_json_chunk():
    payload = b"{not json}" + b" " * 2
    total = 12 + 8 + len(payload)
    data = struct.pack("<4sII", b"glTF", 2, total)
    data += struct.pack("<II", len(payload), CHUNK_JSON) + payload
    with pytest.raises(GlbError, match="not valid JSON"):
        parse_glb(data)


def test_json_root_not_object():
    payload = b"[]" + b"  "
    total = 12 + 8 + len(payload)
    data = struct.pack("<4sII", b"glTF", 2, total)
    data += struct.pack("<II", len(payload), CHUNK_JSON) + payload
    with pytest.raises(GlbError, match="must be an object"):
        parse_glb(data)


def test_missing_asset_version():
    payload = b'{"meshes":[]}' + b" " * 3
    total = 12 + 8 + len(payload)
    data = struct.pack("<4sII", b"glTF", 2, total)
    data += struct.pack("<II", len(payload), CHUNK_JSON) + payload
    with pytest.raises(GlbError, match="asset.version"):
        parse_glb(data)


def test_declared_length_exactly_matches():
    doc, _ = geometry_doc()
    data = build_glb(doc)
    glb = parse_glb(data)
    assert glb.declared_length == len(data)


def test_bin_chunk_data():
    doc, binary = geometry_doc()
    glb = parse_glb(build_glb(doc, binary))
    assert glb.bin_bytes is not None
    assert len(glb.bin_bytes) >= len(binary)


def test_no_bin_chunk_property():
    doc, _ = geometry_doc()
    glb = parse_glb(build_glb(doc))
    assert glb.bin_bytes is None
