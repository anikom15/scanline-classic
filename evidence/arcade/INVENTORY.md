# Arcade General (JAMMA) evidence

Paths are below `var/librashader-test-runs/`. Source:
`doc/jamma/step-4-sd-presets.md`.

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
