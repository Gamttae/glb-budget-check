"""Image header sniffing for embedded PNG, JPEG and WebP textures."""

from __future__ import annotations

import struct
from dataclasses import dataclass


@dataclass
class ImageInfo:
    format: str | None
    width: int | None
    height: int | None
    bytes: int = 0

    @property
    def resolution(self) -> int:
        if self.width is None or self.height is None:
            return 0
        return max(self.width, self.height)

    def as_dict(self) -> dict:
        return {
            "format": self.format,
            "width": self.width,
            "height": self.height,
            "bytes": self.bytes,
        }


def _png(data: bytes) -> ImageInfo | None:
    if len(data) < 24 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return None
    if data[12:16] != b"IHDR":
        return None
    width, height = struct.unpack_from(">II", data, 16)
    return ImageInfo("png", width, height)


def _jpeg(data: bytes) -> ImageInfo | None:
    if len(data) < 4 or data[0:2] != b"\xff\xd8":
        return None
    pos = 2
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            pos += 1
            continue
        marker = data[pos + 1]
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            pos += 2
            continue
        if marker == 0xDA:  # start of scan: no frame header after this
            return None
        length = struct.unpack_from(">H", data, pos + 2)[0]
        if length < 2:
            return None
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            if pos + 9 > len(data):
                return None
            height, width = struct.unpack_from(">HH", data, pos + 5)
            return ImageInfo("jpeg", width, height)
        pos += 2 + length
    return None


def _webp(data: bytes) -> ImageInfo | None:
    if len(data) < 16 or data[0:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    kind = data[12:16]
    if kind == b"VP8X" and len(data) >= 30:
        width = int.from_bytes(data[24:27], "little") + 1
        height = int.from_bytes(data[27:30], "little") + 1
        return ImageInfo("webp", width, height)
    if kind == b"VP8 " and len(data) >= 30:
        if data[23:26] != b"\x9d\x01\x2a":
            return None
        width = struct.unpack_from("<H", data, 26)[0] & 0x3FFF
        height = struct.unpack_from("<H", data, 28)[0] & 0x3FFF
        return ImageInfo("webp", width, height)
    if kind == b"VP8L" and len(data) >= 25 and data[20] == 0x2F:
        b1, b2, b3, b4 = data[21], data[22], data[23], data[24]
        width = ((b2 & 0x3F) << 8 | b1) + 1
        height = ((b4 & 0x0F) << 10 | b3 << 2 | (b2 >> 6)) + 1
        return ImageInfo("webp", width, height)
    return None


def image_info(data: bytes) -> ImageInfo:
    """Identify PNG/JPEG/WebP and read width/height from the header."""
    for parser in (_png, _jpeg, _webp):
        info = parser(data)
        if info is not None:
            info.bytes = len(data)
            return info
    return ImageInfo(None, None, None, len(data))
