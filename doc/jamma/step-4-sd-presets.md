# Step 4: System pipeline and SD presets

Status: done. All seven 4:3 captures are accepted, including the 1024x768 capture re-rendered
after the diagnostic fix.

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
    plan's table says. In this run the diagnostic reached the screen as dim purple, which was
    later fixed (see [Diagnostic color](#diagnostic-color)).
  - Border aspect with deflection, screen angles and magnetic correction 0 and both sizes 35:
    within 0.2% of `OriginalAspect` for every picture case, including 3:2. The rotated 3:4 case is
    pixel-identical to the 4:3 capture, since librashader does not turn the output.
    `arcade/neogeo` measures 9.5% wide, as the plan expects.
  - 320x224 scanline pitch 4.635 px, against 4.625 px per source line from the grid.
  - Interlaced captures show one field, so the one-pixel top and bottom of the circle can be
    missing.

## Open

- None. All seven captures were accepted without tuned values. The 320x240 picture reaching past
  the bezel is expected: its unadjusted active area is in overscan on a display set up for 224
  visible lines.

## Change: JAMMA default sizes are 53%

`arcade/jamma-sd` now takes its defaults from `disp/arcade-jamma-flat.json`, a copy of
`disp/arcade-flat.json`. The copy has `USER_H_SIZE` and `USER_V_SIZE` at 53 instead of 54, and
the user has tuned `ZOOM`, `BEZEL_ZOOM` and `GLOW_WEIGHT` in it. The first draft of this change
used 50; the user chose 53. The shared `arcade-flat` set still gives Neo Geo 54.

The reason is R-Type, an Irem board. Its raster overscans on a real CRT, and it needs more size
trim than the TV-tuned defaults give. The arcade defaults are a starting point, and each user
tunes the size to taste.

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

## Evidence: 4:3 captures

The seven 4:3 Vulkan captures come from two runs: six from `run-xpkumpc2`, and 1024x768 from
`run-wr6qcl09`, rendered after the diagnostic fix. They are in `evidence/arcade/` and listed
under `arcade` in `evidence/sources.json`;
[the inventory](../../evidence/arcade/INVENTORY.md) gives each file and its review state. The
PNGs are untracked, as the other renders are; they go into the archive.

`evidence/archive.py collect` was not run, because it rewrites `MANIFEST.sha256` from
`sources.json` and `var/` here lacks most of the older sources. The arcade entries were added to
the manifest with their hashes. The other files were restored from the previous archive, and
`pack` then built a new archive with both.

## Diagnostic color

The 1024x768 case is rejected by the send. The stages wrote a literal `vec4(1.0, 0.0, 1.0, 1.0)`
whatever their signal was. After the phosphor stage the signal is luminance in nits, so the color
pass divided the literal by `TARGET_NITS` (100) and showed it at about 1% (72, 25, 91).

Every stage diagnostic now comes from `shaders/include/diagnostic.inc`, which writes magenta in the
units of the stage's output and takes the alpha the stage's normal output would carry. Alpha is sync
level or make-up gain, so a diagnostic does not change it. The sync stage writes no sync level on
its own failure, and `framev`, which produces the gain, writes unity gain.

| Signal | Helper |
|---|---|
| RGB and linear light | `diagnostic_rgb` |
| Component (Y, B-Y, R-Y) | `diagnostic_ybr` |
| Y/C and composite | `diagnostic_luma` |
| RF and IQ | `diagnostic_rf` |
| Nits (phosphor, beam) | `diagnostic_nits` |

Limits:

- Y/C, composite and RF diagnostics carry only the luma of magenta, so they show gray. Chroma needs
  a subcarrier phase, which a failed stage cannot assume. When the timing is invalid, the display
  stages fail too and write magenta over it.
- The noise passes other than RF, such as `noise-txrx-dsp`, run on RGB or an encoded signal
  depending on the pipeline. They write the RGB value.
- With sync on green (RGsB), the diagnostic replaces green and with it the sync.

The 1024x768 output is now magenta (255, 88, 252). The other six 4:3 captures are pixel-identical
to the accepted ones.
