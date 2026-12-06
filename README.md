# glb-budget-check

Check a `.glb` / `.gltf` before it ships. One command reports triangles, draw calls, texture
resolution, bones, animations and total shipped bytes, then fails CI when any of them goes
over budget — without opening Blender, Unity or a browser.

No dependencies, no GPU, no network. Python 3.9+.

```console
$ glb-budget-check examples/hero.glb --max-tris 100 --max-texture-res 1024 --max-draw-calls 2
glb-budget-check 0.1.0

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
| Images | Embedded `bufferView` bytes, external files and `data:` URIs; PNG/JPEG/WebP dimensions read from the header |
| Max texture | Largest image width or height |
| Animations / bones | Animation clip count; maximum `joints` length across `skins[]` |
| Bounds | Accessor `min`/`max`, or computed from the BIN chunk when missing; mesh-local coordinates |
| Bytes | GLB file plus external buffers and images on disk |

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
- **Texture resolution is read from file headers only.** KTX2/Basis, DDS and other compressed
  formats are counted by bytes but report an unknown resolution, so `--max-texture-res` cannot
  see them. PNG/JPEG/WebP inside a `bufferView` are covered.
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
