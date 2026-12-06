from __future__ import annotations

import struct

from glb_budget_check.images import image_info

from .conftest import (
    KTX2_MAGIC,
    make_jpeg,
    make_ktx1,
    make_ktx2,
    make_png,
    make_webp_lossless,
    make_webp_lossy,
    make_webp_vp8x,
)


def test_png_dimensions():
    data = make_png(64, 32)
    info = image_info(data)
    assert (info.format, info.width, info.height) == ("png", 64, 32)
    assert info.bytes == len(data)


def test_png_resolution():
    assert image_info(make_png(128, 256)).resolution == 256


def test_png_truncated_header():
    info = image_info(b"\x89PNG\r\n\x1a\n" + b"\x00" * 4)
    assert info.format is None


def test_png_wrong_first_chunk():
    data = bytearray(make_png(4, 4))
    data[12:16] = b"IDAT"
    assert image_info(bytes(data)).format is None


def test_jpeg_dimensions():
    info = image_info(make_jpeg(320, 200))
    assert (info.format, info.width, info.height) == ("jpeg", 320, 200)


def test_jpeg_skips_app_segment():
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00" + b"\x00" * 9
    data = b"\xff\xd8" + app0 + make_jpeg(10, 20)[2:]
    info = image_info(data)
    assert (info.width, info.height) == (10, 20)


def test_jpeg_missing_sof():
    assert image_info(b"\xff\xd8\xff\xd9").format is None


def test_jpeg_truncated_sof():
    data = b"\xff\xd8\xff\xc0\x00\x11\x08\x00"
    assert image_info(data).format is None


def test_webp_vp8x():
    info = image_info(make_webp_vp8x(1920, 1080))
    assert (info.format, info.width, info.height) == ("webp", 1920, 1080)


def test_webp_lossless():
    info = image_info(make_webp_lossless(500, 300))
    assert (info.format, info.width, info.height) == ("webp", 500, 300)


def test_webp_lossy():
    info = image_info(make_webp_lossy(640, 480))
    assert (info.format, info.width, info.height) == ("webp", 640, 480)


def test_webp_bad_riff():
    data = bytearray(make_webp_vp8x(10, 10))
    data[8:12] = b"WAVE"
    assert image_info(bytes(data)).format is None


def test_webp_unknown_chunk():
    data = b"RIFF" + struct.pack("<I", 12) + b"WEBP" + b"XXXX" + struct.pack("<I", 0)
    assert image_info(data).format is None


def test_unknown_format_keeps_byte_count():
    info = image_info(b"not an image at all")
    assert info.format is None
    assert info.bytes == 19
    assert info.resolution == 0


def test_empty_bytes():
    info = image_info(b"")
    assert info.bytes == 0
    assert info.format is None


def test_image_info_as_dict():
    payload = image_info(make_png(8, 8)).as_dict()
    assert payload == {"format": "png", "width": 8, "height": 8, "bytes": 33}


def test_png_bytes_counted():
    data = make_png(2, 2)
    assert image_info(data).bytes == len(data)


def test_ktx2_dimensions():
    info = image_info(make_ktx2(2048, 1024))
    assert (info.format, info.width, info.height) == ("ktx2", 2048, 1024)
    assert info.bytes == 80
    assert info.resolution == 2048


def test_ktx2_levels_and_supercompression_do_not_confuse_header():
    info = image_info(make_ktx2(512, 256, level_count=9, supercompression=2))
    assert (info.format, info.width, info.height) == ("ktx2", 512, 256)


def test_ktx2_truncated_header():
    assert image_info(make_ktx2(64, 64)[:40]).format is None


def test_ktx2_zero_width_is_unknown():
    assert image_info(make_ktx2(0, 64)).format is None


def test_ktx1_dimensions():
    info = image_info(make_ktx1(1024, 512))
    assert (info.format, info.width, info.height) == ("ktx1", 1024, 512)
    assert info.resolution == 1024


def test_ktx1_truncated_header():
    assert image_info(make_ktx1(64, 64)[:40]).format is None


def test_ktx_magic_selects_header_layout():
    ktx1_layout = bytearray(make_ktx1(100, 50))
    ktx1_layout[0:12] = KTX2_MAGIC
    # As KTX2 the width lives at offset 20 (zero here), so the header is unusable.
    assert image_info(bytes(ktx1_layout)).format is None
