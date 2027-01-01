# Arcade General (JAMMA) evidence

Paths are below `var/librashader-test-runs/` unless they start with `librashader-test-runs/` in
`sources.json`, which is the same place. Sources: `doc/jamma/step-4-sd-presets.md` and
`doc/jamma/step-5-medium-presets.md`.

These are the 4:3 captures of `arcade/jamma-sd` with its shipped parameters: librashader CLI
0.12.1, Vulkan, `--frame 1`, 1920x1080. The fixtures are
`tests/share/pixmaps/arcade/arcade-WxH.png`, each rendered at the rate the plan gives for it.

| Source | Run and file | Rendered from | Review |
| --- | --- | --- | --- |
| 320x224 | `run-xpkumpc2/0001-vulkan-aspect_4x3-320x224.png` | Step 4 | Accepted |
| 320x240 | `run-xpkumpc2/0004-vulkan-aspect_4x3-320x240.png` | Step 4 | Accepted |
| 384x224 | `run-xpkumpc2/0005-vulkan-aspect_4x3-384x224.png` | Step 4 | Accepted |
| 512x384 | `run-xpkumpc2/0006-vulkan-aspect_4x3-512x384.png` | Step 4 | Accepted |
| 640x480 | `run-xpkumpc2/0007-vulkan-aspect_4x3-640x480.png` | Step 4 | Accepted |
| 800x600 | `run-xpkumpc2/0008-vulkan-aspect_4x3-800x600.png` | Step 4 | Accepted |
| 1024x768 | `run-wr6qcl09/0009-vulkan-aspect_4x3-1024x768/025-bezel.png` | `a9e1fde9` | Accepted |

"Step 4" is the working tree committed as `42735a9d`. The six captures from `run-xpkumpc2` are
pixel-identical when rendered again from `a9e1fde9`.

The 1024x768 capture from `run-xpkumpc2` showed the diagnostic as dim purple. That was a defect,
so it is replaced and not kept.

Not kept: the 3:4 rotated and 3:2 captures of the 320x224 fixture, and the `arcade/neogeo`
comparison.

## Re-render after the JAMMA size change

`arcade/jamma-sd` now defaults to 53% for both sizes (see
`doc/jamma/step-4-sd-presets.md`). The captures above used 54%. The 18 librashader renders of
the nine fixtures, Vulkan and D3D12, with the shipped parameters are in
`var/librashader-test-runs/run-cdr6dj02`, and all 18 pass. The 1024x768 case shows the diagnostic
in magenta, as the plan requires.

The 1% border check uses the step 4 configuration: both sizes 35, and deflection, screen angles
and magnetic correction 0. Renders are in `var/librashader-test-runs/r3-border`. The drawn border
is the bounding box of pixels with luminance above 0.3, and its aspect is within 0.34% of 4:3 for
every 4:3 fixture. The shipped-parameter renders are in `var/librashader-test-runs/r3-shipped`.
Their deflection curves the border, so the box measure does not apply to them.

## Step 5: medium presets

Accepted. Copies are under `evidence/arcade/librashader-test-runs/`, one folder per run. The
renders are the librashader CLI 0.12.1 harness runs, with the presets' shipped parameters, at
`--frame 1` and 1920x1080.

| Folder | Contents | Review |
| --- | --- | --- |
| `run-yb30aeo0` | `arcade/jamma-med`, 9 fixtures and aspects, Vulkan and D3D12 | Accepted |
| `run-huumowq7` | `arcade/jamma-med-interlace`, the same cases | Accepted |
| `step5-medium-flat` | Vulkan renders with deflection, screen angles and magnetic correction 0, for `tools/measure_capture_aspect.py` | Measurement only |
| `step5-neogeo-compare` | `arcade/neogeo`, 320x224 at 4:3, the side-by-side reference | Comparison |

The shipped-parameter sizes are 53%, so the captures are at the preset's own size. The 450 TVL
tube is the tuned value, recorded in the step notes. The 1% aspect check uses the grid pitch
measured by `tools/measure_capture_aspect.py`. Every picture case is within 0.08% of its ratio.

## Step 6: high presets

Accepted. Copies are under `evidence/arcade/librashader-test-runs/`. The harness renders are
librashader CLI 0.12.1 runs with the presets' shipped parameters, at `--frame 1` and 1920x1080.

| Folder | Contents | Review |
| --- | --- | --- |
| `run-bqmgvjiz` | `arcade/jamma-hi`, 18 cases, Vulkan and D3D12 | Superseded by `run-6huv9x9_` after the review fixes. Kept as history. 1024x768 is the diagnostic, a documented limit |
| `run-wf6znles` | `arcade/jamma-hi-interlace`, 18 cases | Superseded by `run-h_ftjka4` after the review fixes. Kept as history |
| `run-6huv9x9_` | `arcade/jamma-hi`, 18 cases, Vulkan and D3D12 | Accepted. 1024x768 is the diagnostic, a documented limit |
| `run-h_ftjka4` | `arcade/jamma-hi-interlace`, 18 cases | Accepted |
| `step6-high-flat` | Vulkan renders with deflection, screen angles and magnetic correction 0, at shipped sizes | Measurement |
| `step6-high-measure-35` | Size 35, the same settings, for 320x240 and 800x600 | Measurement |

The `step6-high-flat` folder also holds a debugging contact sheet, which is not archived.
