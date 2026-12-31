# Step 4: System pipeline and SD presets

Status: built and checked. One exit criterion is open: the visual baselines need a reviewer.

## Built

- `presetdata/pipelines/send/sys/timing-arcade.json`: the Arcade send, scaled as `timing.json`.
- `presetdata/pipelines/sys/rgb-jamma.json`: the shared system pipeline, a copy of
  `sys/rgb.json`. The working rate follows the detected class in the shaders.
- `presetdata/params/sys/arcade/base.json`: `TIMING_PROFILE` 0 only.
- `presetdata/params/arcade/jamma-sd.json`: `ARCADE_MONITOR` 0 and `ARCADE_INTERLACE` 1.
- `presetdata/input/arcade/jamma-sd.json`: the neogeo pipelines with the two new ones.
- `tests/share/pixmaps/arcade/`: the seven fixtures of the plan's table, grayscale, each with a
  border, a 16-pixel grid, a circle, a corner patch and a line group. Made with ImageMagick.
- Harness: a preset with `TIMING_PROFILE` 0 gets its cases from the fixtures, with each
  fixture's rate and `--aspect-ratio`. `.vscode/retroarch.json` maps `arcade/jamma-*` to the
  system `jamma`.

## Deviation: parameter values belong in parameter sets

The first draft put the monitor and interlace values in `parameter_overrides`. PresetGen never
reads that key; it writes only `parameter_sets`. The values now live in
`params/arcade/<preset>.json`. A test builds the preset with PresetGen and reads the values.

## Defect found and fixed: leftover mode 0 paths

The first `jamma-sd` render showed only vertical lines and a gradient, with no diagnostic.
The librashader `--intermediates` renders showed the picture intact through
`phosphor-trichrome` and collapsing at `beam`. Step 2 had left three mode 0 paths:

| File | Mode 0 behavior | Effect on Arcade General |
| --- | --- | --- |
| `display-beam-frame.inc` | source width 1, no centering | rows accumulate in `beam` |
| `framev.slang` | field from `FrameCount` | field can disagree with the send |
| `frameh-fetch.slang` | dot phase carried between lines | zigzag vertical edges |

All three now follow the catalog path, which leaves modes above 0 unchanged. The Step 3 tests
could not see this, because they check the Timing records and not their consumers.

Existing tests that walk every shipped preset now allow for Arcade General: the send route test
expects `timing-arcade`, and the consumer-precision preset walk skips profile 0.

## Verification

- `build.py` passes; `lint_shaders --strict-structure` and `lint_py` pass.
- Full test suite with `SCANLINE_VULKAN_TESTS=1`: 473 tests OK, 1 skipped.
- RetroArch compile, stable and nightly, Vulkan and D3D12: 4 passed. The local config needs a
  `jamma` system; the Neo Geo core and content were used.
- librashader CLI 0.12.1, Vulkan and D3D12: 9 of 9 cases render. The CLI needs
  `C:\msys64\clang64\bin` and `C:\msys64\mingw64\bin` on `PATH`.
- Vulkan captures, frame 1, 1920x1080:
  - The eight cases from 320x224 to 800x600 show the picture; 1024x768 shows the diagnostic, as the
    plan's table says. The diagnostic reaches the screen as a dim purple, not pure magenta, so
    a search for (1, 0, 1) pixels cannot detect it.
  - Border aspect with deflection, screen angles and magnetic correction 0 and both sizes 35:
    within 0.2% of `OriginalAspect` for every picture case, including 3:2. The rotated 3:4 case is
    pixel-identical to the 4:3 capture, since librashader does not turn the output.
    `arcade/neogeo` measures 9.5% wide, as the plan expects.
  - 320x224 scanline pitch 4.635 px, against 4.625 px per source line from the grid.
  - Interlaced captures show one field, so the one-pixel top and bottom of the circle can be
    missing.

## Open

- A reviewer must look at the captures and record any tuned values. Accepted captures are then
  archived as `evidence/README.md` describes.

## Rotation (vertical games)

The plan missed that the send must read the raster's aspect. For a vertical game the source
arrives unrotated, `OriginalAspect` is the upright picture's 3:4, and `Rotation` is 1 or 3. The
send read `OriginalAspect`, so it derived a raster of the wrong shape. The send and the two
beam setups now read `OriginalAspectRotated`.

No pass rotates the image. RetroArch's source (`master`, read 2026-12-31) shows that the
final pass gets the rotated `mvp`, and that the Vulkan chain swaps width and height for
viewport-scaled passes, so frameh needs no rotation and a rotation in bezel would double it.
The D3D12 driver sizes these passes differently: its viewport scale does not swap, and its
final-pass swap assigns the width to both axes. This has not been tried on a real core.

## Vertical zoom option

`OPTION_TATE_ZOOM` (in `config/options.skel.cfg`, default value 1.1, off unless defined) zooms
rotated content, `Rotation` 1 or 3, by its value. It works like `OPTION_NOBEZEL_ZOOM`, and it
also zooms the bezel, which is still drawn. `crt-curve.slang` zooms the image in
`curve_zoom_factor()`, and `bezel.slang` divides the bezel's `scale` by it in the vertex stage.
Both shaders read `Rotation` from their push blocks.

Checked with a scratch build that defines the option: the 3:4 rotated render changes by 180,871
pixels, and the 4:3 unrotated render is identical. The picture grows by about 9%.

## Open: D3D12 aspect

The user reports that the D3D12 output is oriented correctly but has a 4:3 ratio. The driver
sizes viewport-scaled passes differently from Vulkan (see the rotation section). It is not
fixed here and needs a real-core test.
