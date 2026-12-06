"""GLB container parsing with the standard library only."""

from __future__ import annotations

import json
import struct
from dataclasses import dataclass

GLB_MAGIC = b"glTF"
CHUNK_JSON = 0x4E4F534A
CHUNK_BIN = 0x004E4942


class GlbError(Exception):
    """Raised when a .glb/.gltf file cannot be read as a glTF 2.0 asset."""


@dataclass
class Chunk:
    type: int
    data: bytes

    @property
    def kind(self) -> str:
        if self.type == CHUNK_JSON:
            return "JSON"
        if self.type == CHUNK_BIN:
            return "BIN"
        return f"0x{self.type:08X}"


@dataclass
class GlbFile:
    version: int
    declared_length: int
    chunks: list[Chunk]
    warnings: list[str]

    @property
    def bin_bytes(self) -> bytes | None:
        for chunk in self.chunks:
            if chunk.type == CHUNK_BIN:
                return chunk.data
        return None

    def json_document(self) -> dict:
        for chunk in self.chunks:
            if chunk.type == CHUNK_JSON:
                payload = chunk.data.rstrip(b"\x00 ")
                try:
                    text = payload.decode("utf-8")
                except UnicodeDecodeError as exc:
                    raise GlbError(f"JSON chunk is not valid UTF-8 ({exc.reason})") from exc
                try:
                    doc = json.loads(text)
                except json.JSONDecodeError as exc:
                    raise GlbError(
                        f"JSON chunk is not valid JSON: {exc.msg} (line {exc.lineno})"
                    ) from exc
                if not isinstance(doc, dict):
                    raise GlbError("glTF JSON root must be an object")
                asset = doc.get("asset")
                if not isinstance(asset, dict) or "version" not in asset:
                    raise GlbError('glTF JSON has no asset.version (not a glTF 2.0 asset)')
                return doc
        raise GlbError("GLB has no JSON chunk")


def parse_glb(data: bytes) -> GlbFile:
    if len(data) < 12:
        raise GlbError(f"file is {len(data)} bytes, shorter than the 12-byte GLB header")
    magic, version, declared = struct.unpack_from("<4sII", data, 0)
    if magic != GLB_MAGIC:
        raise GlbError(f"not a GLB file: magic is {magic!r}, expected b'glTF'")
    if version != 2:
        raise GlbError(f"unsupported GLB container version {version}; only version 2 is defined")
    if declared < 12:
        raise GlbError(f"GLB header declares an impossible length of {declared} bytes")
    if declared > len(data):
        raise GlbError(
            f"GLB is truncated: header declares {declared} bytes but file has {len(data)}"
        )
    warnings: list[str] = []
    if declared < len(data):
        warnings.append(f"{len(data) - declared} trailing byte(s) after the declared GLB length")

    end = declared
    offset = 12
    chunks: list[Chunk] = []
    while offset < end:
        if offset + 8 > end:
            raise GlbError(f"truncated chunk header at byte {offset}")
        length, chunk_type = struct.unpack_from("<II", data, offset)
        offset += 8
        if offset + length > end:
            raise GlbError(
                f"chunk 0x{chunk_type:08X} at byte {offset - 8} declares {length} bytes, "
                f"past the end of the GLB"
            )
        chunks.append(Chunk(chunk_type, data[offset : offset + length]))
        offset += length

    json_chunks = [chunk for chunk in chunks if chunk.type == CHUNK_JSON]
    if not json_chunks:
        raise GlbError("GLB has no JSON chunk")
    if chunks[0].type != CHUNK_JSON:
        raise GlbError("first GLB chunk must be the JSON chunk")
    if len(json_chunks) > 1:
        raise GlbError("GLB has more than one JSON chunk")

    glb = GlbFile(version=version, declared_length=declared, chunks=chunks, warnings=warnings)
    glb.json_document()  # validate early so the error names the JSON problem
    return glb
