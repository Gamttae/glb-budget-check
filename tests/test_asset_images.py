from __future__ import annotations

import base64

import pytest

from glb_budget_check.asset import AssetError, analyze_asset, load_asset

from .conftest import (
    geometry_doc,
    make_jpeg,
    make_ktx1,
    make_ktx2,
    make_png,
    make_webp_vp8x,
    write_glb,
    write_gltf,
)


def test_png_texture_in_glb(tmp_path):
    image = make_png(256, 128)
    doc, binary = geometry_doc(image_data=image, image_mime="image/png")
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert len(stats.images) == 1
    ref = stats.images[0]
    assert (ref.width, ref.height) == (256, 128)
    assert ref.format == "png"
    assert ref.source == "buffer"
    assert stats.textures == 1
    assert stats.max_texture_res == 256


def test_jpeg_texture_in_glb(tmp_path):
    doc, binary = geometry_doc(image_data=make_jpeg(64, 32), image_mime="image/jpeg")
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.images[0].format == "jpeg"
    assert stats.max_texture_res == 64


def test_webp_texture_in_glb(tmp_path):
    doc, binary = geometry_doc(image_data=make_webp_vp8x(2048, 1024), image_mime="image/webp")
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.images[0].format == "webp"
    assert stats.max_texture_res == 2048


def test_image_bytes_counted(tmp_path):
    image = make_png(8, 8)
    doc, binary = geometry_doc(image_data=image)
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.images[0].bytes == len(image)


def test_largest_image(tmp_path):
    doc, binary = geometry_doc(image_data=make_png(4, 4))
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.largest_image is not None
    assert stats.largest_image.width == 4


def test_external_image_file(tmp_path):
    image = make_png(16, 16)
    (tmp_path / "tex.png").write_bytes(image)
    doc, binary = geometry_doc()
    doc["images"] = [{"uri": "tex.png"}]
    doc["textures"] = [{"source": 0}]
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.images[0].source == "file"
    assert stats.images[0].width == 16
    assert stats.total_bytes >= stats.bytes + len(image)


def test_data_uri_image(tmp_path):
    image = make_png(32, 32)
    uri = "data:image/png;base64," + base64.b64encode(image).decode("ascii")
    doc, binary = geometry_doc()
    doc["images"] = [{"uri": uri, "mimeType": "image/png"}]
    doc["textures"] = [{"source": 0}]
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.images[0].source == "data-uri"
    assert stats.images[0].width == 32


def test_missing_external_image_warns(tmp_path):
    doc, binary = geometry_doc()
    doc["images"] = [{"uri": "missing.png"}]
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.images[0].width is None
    assert any("not found" in warning for warning in stats.warnings)


def test_image_uri_outside_folder_refused(tmp_path):
    doc, binary = geometry_doc()
    doc["images"] = [{"uri": "../secret.png"}]
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert any("outside" in warning for warning in stats.warnings)


def test_missing_external_buffer_warns(tmp_path):
    doc, binary = geometry_doc(minmax=False)
    path = write_gltf(tmp_path / "t.gltf", doc, binary)
    (tmp_path / "geometry.bin").unlink()
    stats = analyze_asset(str(path))
    assert any("not found" in warning for warning in stats.warnings)
    assert stats.bbox_min is None


def test_missing_buffer_with_minmax_still_has_bounds(tmp_path):
    doc, binary = geometry_doc()
    path = write_gltf(tmp_path / "t.gltf", doc, binary)
    (tmp_path / "geometry.bin").unlink()
    stats = analyze_asset(str(path))
    assert stats.bbox_min == (0.0, 1.0, 0.0)


def test_draco_bounds_not_read_from_bin(tmp_path):
    doc, binary = geometry_doc(minmax=False)
    doc["extensionsRequired"] = ["KHR_draco_mesh_compression"]
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.bbox_min is None


def test_unsupported_extension(tmp_path):
    path = tmp_path / "mesh.obj"
    path.write_text("v 0 0 0")
    with pytest.raises(AssetError, match="unsupported file type"):
        load_asset(str(path))


def test_invalid_gltf_json(tmp_path):
    path = tmp_path / "bad.gltf"
    path.write_text("{not json")
    with pytest.raises(AssetError, match="not valid JSON"):
        load_asset(str(path))


def test_gltf_root_list(tmp_path):
    path = tmp_path / "bad.gltf"
    path.write_text("[1,2]")
    with pytest.raises(AssetError, match="root must be an object"):
        load_asset(str(path))


def test_mesh_without_attributes_errors(tmp_path):
    doc, binary = geometry_doc()
    del doc["meshes"][0]["primitives"][0]["attributes"]
    with pytest.raises(AssetError, match="attributes"):
        analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))


def test_skin_not_object_errors(tmp_path):
    doc, binary = geometry_doc(skin_joints=2)
    doc["skins"] = ["nope"]
    with pytest.raises(AssetError, match="skin 0"):
        analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))


def basisu_texture(source: int = 0) -> dict:
    return {"extensions": {"KHR_texture_basisu": {"source": source}}}


def test_ktx2_basisu_texture_in_glb(tmp_path):
    image = make_ktx2(2048, 1024, level_count=12, supercompression=2)
    doc, binary = geometry_doc(image_data=image, image_mime="image/ktx2")
    doc["textures"] = [basisu_texture(0)]
    doc["extensionsUsed"] = ["KHR_texture_basisu"]
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    ref = stats.images[0]
    assert (ref.format, ref.width, ref.height) == ("ktx2", 2048, 1024)
    assert ref.source == "buffer"
    assert ref.bytes == len(image)
    assert stats.max_texture_res == 2048
    assert stats.textures == 1
    assert not any("KHR_texture_basisu" in warning for warning in stats.warnings)


def test_ktx2_basisu_external_file(tmp_path):
    image = make_ktx2(512, 512)
    (tmp_path / "tex.ktx2").write_bytes(image)
    doc, binary = geometry_doc()
    doc["images"] = [{"uri": "tex.ktx2", "mimeType": "image/ktx2"}]
    doc["textures"] = [basisu_texture(0)]
    doc["extensionsUsed"] = ["KHR_texture_basisu"]
    path = write_gltf(tmp_path / "t.gltf", doc, binary)
    stats = analyze_asset(str(path))
    assert stats.images[0].format == "ktx2"
    assert stats.images[0].source == "file"
    assert stats.max_texture_res == 512
    assert stats.total_bytes >= stats.bytes + len(image)


def test_ktx1_texture_in_glb(tmp_path):
    image = make_ktx1(1024, 768)
    doc, binary = geometry_doc(image_data=image, image_mime="image/ktx")
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.images[0].format == "ktx1"
    assert stats.max_texture_res == 1024


def test_basisu_pointing_at_png_warns(tmp_path):
    doc, binary = geometry_doc(image_data=make_png(64, 64), image_mime="image/png")
    doc["textures"] = [basisu_texture(0)]
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert any("not KTX2" in warning for warning in stats.warnings)
    assert stats.images[0].format == "png"


def test_basisu_missing_source_warns(tmp_path):
    doc, binary = geometry_doc(image_data=make_ktx2(32, 32), image_mime="image/ktx2")
    doc["textures"] = [basisu_texture(7)]
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert any("does not reference an image" in warning for warning in stats.warnings)


def test_max_texture_res_gate_catches_ktx2(tmp_path):
    from glb_budget_check.cli import main

    doc, binary = geometry_doc(image_data=make_ktx2(4096, 2048), image_mime="image/ktx2")
    doc["textures"] = [basisu_texture(0)]
    path = write_glb(tmp_path / "t.glb", doc, binary)
    assert main([str(path), "--max-texture-res", "2048", "--quiet"]) == 1
    assert main([str(path), "--max-texture-res", "4096", "--quiet"]) == 0
