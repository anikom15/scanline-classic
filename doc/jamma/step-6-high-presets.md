# Step 6: High presets

Status: in progress. The presets build, compile on RetroArch (8 of 8), and render. Step 6 is not
done. One high progressive case shows the diagnostic, two captures cannot be measured at the
shipped sizes, the frame-scale criterion is not met above 600 lines, and the captures need review.
One exit item needs a real core.

## Built

- Sampling: `sys_bandlimit_sample_position()` accepts output indices below 2^21
  (`shaders/include/sys-bandlimit-filter.inc`). The test
  `test_bandlimit_positions_up_to_two_to_the_twenty_first` in
  `tests/shader_tests/consumer_precision/test_consumer_sampling.py` was written first and failed at
  2^20, then passed after the change. Index 2^21 is still rejected. Its input widths are whole, as
  the fixed path requires: source line widths are whole, while the output is the working width,
  which may be fractional.
- Working texture: `presetdata/pipelines/sys/rgb-jamma.json` bandlimit output is 2048 x 1024, as the
  plan's "must change" table says. Step 4 left it at 1024 x 1024, so a high-res field (up to
  2^21 samples) did not fit. This was the cause of the magenta frame at 640x480 before the fix.
  `test_arcade_working_texture_holds_a_high_res_field` checks it. The `jamma-sd` and `jamma-med`
  librashader renders are identical to their accepted baselines (0 difference).
- `presetdata/pipelines/disp/crt-rgb-hi.json`: filter 2112 x 1125, frame 1260 rows, as the plan's
  table says.
- `presetdata/params/disp/arcade-high.json`: cutoff 13 MHz, stopband 16 MHz.
- `presetdata/params/arcade/jamma-hi.json` (monitor 2, interlace 0) and `jamma-hi-interlace.json`
  (monitor 2, interlace 1). Inputs are `presetdata/input/arcade/jamma-hi*.json`, with
  `disp/arcade-jamma-flat.json`, `disp/tvl-m-450.json` and `disp/arcade-high.json`.

  The 450 TVL tube is a starting value carried over from medium. It was not chosen for high
  content, and the reviewer should tune it.

## Checks

- `tests/shader_tests/test_arcade_medium_fit.py`, `HighPresetFitTests`: every accepted high source
  at 320, 512 and 640 wide, 50 to 62 Hz. The send accepts the frame, the filter's 1125 rows and
  2112 columns hold it, and the interlaced frame fits 1260 rows. Progressive sources up to 600
  lines have a `framev` scale of at least 2. Taller ones have at least 1, which is the plan's known
  limit. The test does not cover widths above 640, and so it missed the 1024-wide case below.
- `tests/test_generators.py` checks the profile, monitor and interlace of `jamma-hi` and
  `jamma-hi-interlace`. `tests/test_shader_compilation_presets.py` maps `crt-rgb-hi` to the SD RGB
  send.
- RetroArch, `tests/harness/compile-retroarch.py --system jamma`: both presets pass on stable and
  nightly, Vulkan and D3D12 (8 of 8).
- librashader harness, 18 cases per preset: every case renders.
- The full Python suite (514 tests, 282 GPU-gated skipped) passes. The sampling tests pass with
  `SCANLINE_VULKAN_TESTS=1`.
- `test_parallel_unittest_runner.py` failed on the new sampling test, because the frozen mapping
  has no entry for it. The check now lists tests added after the baseline explicitly, and still
  fails on any other unmapped test.

## Renders at the shipped sizes

The measurement renders use the shipped sizes and curvature zero, in
`var/librashader-test-runs/step6-high-flat/`. Only `jamma-hi` 1024x768 shows the diagnostic.

| Case | `jamma-hi` | `jamma-hi-interlace` |
| --- | --- | --- |
| 320x224 (4:3, rotated, 3:2) | picture, +0.08%, +0.08%, +0.08% | picture, the same |
| 320x240 | picture, not measurable (grid) | picture, not measurable |
| 384x224 | picture, +0.04% | picture, +0.04% |
| 512x384 | picture, +0.06% | picture, +0.06% |
| 640x480 (progressive, 480 lines) | picture, +0.06%, 2.19 px per line | picture, the same |
| 800x600 | picture, not measurable (grid) | picture, not measurable |
| 1024x768 | **diagnostic** | medium i, picture, +0.05% (grid) |

The rotated case is checked against 4:3, the inverse of 3:4.

## Open: `jamma-hi` 1024x768 shows the diagnostic

`jamma-hi` at 1024x768 (H = 768, progressive) shows the diagnostic over the whole frame.
`jamma-hi-interlace` shows the picture, since it scans the same source as 384 lines.

The failure is in `display-clamp-rgb` (the clamp stage). Intermediate renders
(`harness --intermediates`) show magenta in exactly the data rows, and none outside them. The
send accepts the frame (the reference gives 799 lines at 60 Hz).

Likely cause, from reading `shaders/include/clamp-math.inc` and `clamp-render.inc`, not confirmed
on the GPU: at 1024 wide and 60 Hz the line rate is 47.9 kHz, with 799 lines and the plan's
minimum blanking of 16% (390 clocks). The clamp window is the gap between the end of sync and the
active start, less its guard. Here that is about 20 clocks, about 5 after guards, or about 2.6
samples. The 800x600 case passes with about 6 clocks, about 4.7 samples. The clamp rejects a
line whose window is too small.

Options, for the user to decide:

1. **Raise the minimum blanking** by lowering the 0.84 active limit (for example to 0.80). This
   changes the derivation only for sources that reach that limit. It needs the 12-source table and
   the `jamma-sd` and `jamma-med` identity checks rerun. It is not verified that 0.80 fixes this
   case.
2. **Change the clamp window** in shared code. This affects every system, so it needs the full
   baseline comparison, and I would not do it first.
3. **Accept it as a limit.** The 1024x768 progressive case would show the diagnostic, and the
   plan's table would say so.

## Open: measuring 320x240 and 800x600

The grid method (`tools/measure_capture_aspect.py`) needs about 2 px per source line. It measured
640x480 progressive at 2.19 px per line, and it fails at 800x600 (1.83 px per line) and at the
320x240 shipped size, where the picture overscans. The border-box method returned the same
1320x1006 box for every tall case, which does not match the picture. I did not find the cause.

The aspect does not depend on size (the design makes it exact), so a measurement-only render at a
smaller size would give the ratio for these two. The accepted captures would still use the shipped
sizes. This needs the user's decision, since it changes the measurement method again.

## Open: framev scale and the plan's criterion

The plan asks for a progressive `framev` scale of at least 2. Progressive sources above about 600
lines draw at scale 1 (the plan's known limit), so that criterion is not met for them. The fit test
asserts scale 1 there. The plan needs amending, or the criterion needs a different statement.

## Open: review and a real core

- The captures are in `var/librashader-test-runs/`: `run-bqmgvjiz` (`jamma-hi`) and `run-wf6znles`
  (`jamma-hi-interlace`), both after the texture fix. They are not accepted or archived.
- The reviewer records tuned values, including the tube TVL for high content.
- One vertical game is tried on a real core, as the plan requires. This needs the user.

## Not done

- Nothing is archived in `evidence/`, and nothing is accepted.
