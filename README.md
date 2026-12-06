# glb-budget-check

Check a `.glb` / `.gltf` before it ships. One command reports triangles, draw calls, texture
resolution, bones, animations and total shipped bytes, then fails CI when any of them goes
over budget — without opening Blender, Unity or a browser.

No dependencies, no GPU, no network. Python 3.9+.

```console
$ glb-budget-check examples/hero.glb --max-tris 100 --max-texture-res 1024 --max-draw-calls 2
glb-budget-check 0.1.1

examples/hero.glb  (glb, 6 KB; 6,004 bytes)
  meshes / primitives   2 / 2
  draw calls (est.)     3
  vertices              50
  triangles             64
  materials / textures  2 / 1
  animations / bones    2 / 24
  bounds (mesh-local)   [0, 0, 0] .. [4, 4, 0.5]
  images                1 (largest 2048x512 png, 3.9 KB)

Budget
  OK    triangles                64 <= 100 tris
  FAIL  draw calls                3 >  2 calls
  FAIL  max texture           2,048 >  1,024 px

Result: FAIL (2 budget(s) exceeded)
$ echo $?
1
```

## Install

```bash
pip install git+https://github.com/Gamttae/glb-budget-check.git
```

Or run it from a checkout without installing: `python -m glb_budget_check hero.glb`.

## What it measures

| Metric | How it is derived |
| --- | --- |
| Meshes / primitives | `meshes[]` and every `primitives[]` entry |
| Draw calls (est.) | Primitives of every mesh reachable from the default scene; a mesh used by three nodes counts three times |
| Vertices | `POSITION` accessor `count`, summed per primitive |
| Triangles | Index count (or vertex count when unindexed), converted by primitive mode: triangles, strip, fan |
| Materials / textures | `materials[]`, `textures[]` |
| Images | Embedded `bufferView` bytes, external files and `data:` URIs; PNG, JPEG, WebP, KTX2 (Basis Universal) and KTX1 dimensions read from the header |
| Max texture | Largest image width or height |
| Animations / bones | Animation clip count; maximum `joints` length across `skins[]` |
| Bounds | Accessor `min`/`max`, or computed from the BIN chunk when missing; mesh-local coordinates |
| Bytes | GLB file plus external buffers and images on disk |

### Compressed textures (KTX2 / Basis Universal)

KTX2 is the container KHR_texture_basisu uses, and it is what most engines now ship instead
of PNG. The tool reads the 80-byte KTX2 header with `struct`:

- identifier `\xabKTX 20\xbb\r\n\x1a\n` at byte 0
- `vkFormat` at 12, `pixelWidth` at 20, `pixelHeight` at 24, `pixelDepth` at 28
- `levelCount` at 40, `supercompressionScheme` at 44

The older KTX1 header (`\xabKTX 11\xbb\r\n\x1a\n`, `pixelWidth` at 36,
`pixelHeight` at 40) is read too. Textures that point at a KTX2 image through
`textures[].extensions.KHR_texture_basisu.source` are followed, counted in `textures`, and
included in `--max-texture-res`; a basisu source that is missing or points at a non-KTX2
image produces a warning instead of silently passing. Basis Universal supercompression
(ETC1S/UASTC) does not change the header layout, so both variants report their real
dimensions.

```console
$ glb-budget-check crate.glb --max-texture-res 2048
glb-budget-check 0.1.1

crate.glb  (glb, 1.8 MB; 1,800,004 bytes)
  ...
  images                3 (largest 4096x4096 ktx2, 1.2 MB)

Budget
  FAIL  max texture           4,096 >  2,048 px
```

The GLB container is parsed with `struct` and `json`: 12-byte header, JSON and BIN chunks,
padding, chunk order. Bad magic, wrong version, truncation, a missing JSON chunk and malformed
JSON are reported as errors with the byte offset where possible.

## CI gate

Every `--max-*` flag is a gate. Exit code is `1` when any asset exceeds a limit:

```bash
glb-budget-check assets/*.glb \
  --max-tris 25000 \
  --max-draw-calls 30 \
  --max-texture-res 2048 \
  --max-bytes 3MB
```

```yaml
- name: Asset budget
  run: |
    pip install git+https://github.com/Gamttae/glb-budget-check.git
    glb-budget-check assets/**/*.glb --max-tris 25000 --max-bytes 3MB
```

Available limits: `--max-tris`, `--max-vertices`, `--max-draw-calls`, `--max-texture-res`,
`--max-bytes`, `--max-materials`, `--max-bones`, `--max-animations`. Sizes accept bytes or
suffixes such as `500KB`, `2MB`, `1.5MiB`.

## Output and exit codes

```bash
glb-budget-check hero.glb                 # aligned table
glb-budget-check hero.glb --markdown      # or --format markdown
glb-budget-check hero.glb --json          # or --format json
```

| Exit code | Meaning |
| --- | --- |
| 0 | Asset read; no budget exceeded |
| 1 | One or more budgets exceeded |
| 2 | Unreadable asset or invalid arguments |

The JSON output contains `assets[]` (every metric plus per-image width/height/bytes),
`budget`, `violations[]` and `gate{checked,failed}`.

## Caveats and limits

- **Draw calls are an estimate.** It counts mesh primitives reachable from the default scene
  and multiplies per node instance. It ignores material batching, instancing extensions
  (`EXT_mesh_gpu_instancing`), occlusion, LOD selection, shadow passes and the engine's own
  sorting. Treat it as a relative gate, not a profiler number.
- **Vertices are counted per primitive.** A vertex shared by two primitives is counted twice,
  which matches what the GPU processes and is the conservative choice for a budget.
- **Bounds are mesh-local.** Node transforms, skinning and morph targets are not applied, and
  accessor `min`/`max` values are trusted when present (as glTF requires).
- **Texture resolution is read from file headers only.** PNG, JPEG, WebP, KTX2 (including
  Basis Universal ETC1S/UASTC) and KTX1 headers are parsed, so `--max-texture-res` sees them
  wherever they live (bufferView, external file or `data:` URI). DDS, ASTC and other formats
  are still counted by bytes with an unknown resolution, and a KTX2 header with
  `pixelWidth == 0` cannot be measured. No texture is decoded, so GPU memory and mip cost are
  not estimated.
- **External files must live inside the asset folder.** URIs with `..` or an absolute path are
  refused with a warning, and missing sidecars count 0 bytes. `data:` URIs are already part of
  the file size.
- **Compressed geometry (Draco/meshopt) is not decoded.** Vertex/triangle counts still come
  from accessor counts, but bounds are only available if the accessor ships `min`/`max`.
- **One file at a time is fully inspected.** A scene split across several glTF files is not
  resolved beyond buffers and images referenced by the file you pass.
- **GLB version 1 is rejected** (it has a different layout and is effectively obsolete); only
  glTF 2.0 is supported.
- **Animation "bones" is the maximum joints per skin**, not the number of animated nodes, and
  does not reflect per-frame skinning cost.

## License

MIT
