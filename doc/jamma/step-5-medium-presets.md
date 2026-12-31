# Step 5: Medium presets

Status: in progress. The sampling core and the filter wiring are done and checked. The medium
presets are built and compile, and their captures are reviewed. The captures are not yet in
`evidence/`.

## Filter wiring

- `display_ratio_from_rates()` in `shaders/include/display-ratio.inc` reduces the working and
  output sample rates from Timing records 9 and 8 to 1, 4/3, 3/2 or 2. The quotient must match
  within a relative 1e-5. That tolerance is needed because the catalog SD output rate is an
  effective rate (`rounded width * clock / nominal`), not an exact 16 MHz. Other rates give no
  ratio.
- The non-VGA path of `display_rgb_sample()` uses `display_ratio_sample_position()` with that
  ratio. A rate pair with no allowed ratio renders the diagnostic. The VGA branches are unchanged,
  and the VGA 1:1 branch still calls `display_fixed_sample_position()`.
- `Delta` is `den / num` from the same ratio, so the 2:1 SD filter keeps exactly 0.5. It is passed
  to `display_rgb_filter_design()` as `nominal_delta`, which the VGA path does not use.
- `display_rgb_frame()` and `display_rgb_frame_from_timing()` return the ratio as `SampleRatioOut`,
  and `display_rgb_sample()` takes it as `sample_ratio`. The production filters and the test
  harness callers are updated.
- The legacy `display_rgb_frame()` path (test harness only) falls back to the width-derived Delta
  when its rates give no allowed ratio. It used to use 0.5 in every case, so this differs only
  for rates that are not 2:1, 4/3, 3/2 or 1:1.
- Not wired: `display-ybr-filter.inc`. The medium and high presets are RGB only.
- Behavior change: the 2:1 path used to accept any shift. It now accepts only [-1, 0], as the
  sampler does. The catalog raster range is measured in [Deskew offset range](#deskew-offset-range);
  the arcade path is checked by the capture below.

## Done

- `display_ratio_sample_position()` in `shaders/include/display-sampling.inc`. It maps output index
  `i` to `(i + shift) * num / den` for the ratios 1, 4/3, 3/2 and 2. The index part is integer
  arithmetic, and only the shift term is binary32. Unsupported ratios return no position.
- The existing `display_fixed_sample_position()` is unchanged. The 2:1 and 1:1 callers keep their
  results.
- Tests in `tests/shader_tests/test_display_ratio_position.py` compare the GPU result with exact
  rational arithmetic in Python, for every ratio, a range of indices and shifts, and three field
  lengths. They also check the split of index between line start and output x, the ratio-2 agreement
  with the 2:1 mapping, rejected ratios, and the field boundaries.

## Review findings and resolution

The four review points were reproduced on the GPU and resolved as follows.

- **Tie rounding (fixed).** The shift term is now computed by `fp32x_sample_position`, which the
  VGA path already uses. Index 2, ratio 4/3, shift -0.125000015 gives nearest 2, as the exact
  rational value does.
- **Large shifts (fixed by a domain limit).** The sampler accepts shifts in [-1, 0], the VGA
  domain. Shift -999.75 is rejected instead of mapped to 0.33325. Test: out-of-domain shifts return
  no position.
- **Index endpoint (fixed).** The index is checked as an integer before it is rounded to binary32.
  The index is at most 2^21 - 1, so it is exact.
- **Nearest index above 2^24 (fixed).** The cap keeps every source position below 2^22, so the
  nearest index is exact in binary32.

## Limits

- `shift` must be in [-1, 0]. The fixed filter path stays inside this range (see
  [Deskew offset range](#deskew-offset-range)), so its caller needs no index adjustment.
- The index and `output_length` are at most 2^21, the working texture size. Source positions stay
  below 2^22, the bound of `fp32x_sample_position`.
- The floor and nearest indices are exact. The fraction is exact or within 2^-24, as the FP32X
  sampler documents.
- Field boundaries: a shift can reach `-index` but never the upper bound, since shifts are at most 0
  and the upper bound is `length - index`. A field of length `index` has no samples at shift 0.
- Tests: 4,000 seeded random binary32 shifts in [-1, 0], across all ratios, indices and field lengths,
  match exact rational arithmetic, floor and nearest exactly.

## Deskew offset range

The filters build the shift from a row-carry term and an H-sync term. `LineCarryClocks` is 0 in
both frame functions, so only the H-sync term remains: the exact physical line start minus the
stored start.

Measured on the GPU with the filters' own functions, on 2026-12-31: all 23 catalog modes, output
rates from 13.5 to 64 MHz, 11 source heights, both frame and field parities, every line (2,591,532
lines for each line split). Nothing was rejected.

| Line split | Lines outside [-1, 0] | Minimum | Maximum |
| --- | --- | --- | --- |
| Raster (the fixed path) | 0 | -0.999996 | 0 |
| Uniform (the VGA path) | 156,858 | -156.45 | 12.03 |

- The values outside the range are all on `sfc` and `psx`, whose rasters have line exceptions that
  the uniform split does not follow. The shipped VGA presets use only `pcengine` and `md`. This
  concerns the existing VGA filter, not the new sampler, and was not changed. What it renders if one
  of those profiles is selected on a VGA preset was not tried.
- Arcade General (profile 0) has no catalog modes and was not measured. Its fixed path takes the
  stored start as the rounded-up exact start, so the same range is expected.

Checked against the plan:

- Sampling tests cover the four distinct ratios behind the six monitor and rate combinations,
  with shifts and field boundaries.
- Results at ratio 2 are unchanged: the 2:1 fixed sampler is untouched, and the full suite passes.

## Presets

- `presetdata/pipelines/disp/crt-rgb-med.json`: the SD display pipeline with the frame scale at 940
  rows. The filter stays 2048 x 512, as the plan's table says.
- `presetdata/params/disp/arcade-medium.json`: `DISPLAY_CUTOFF` 9.75 and `DISPLAY_STOPBAND` 12, the
  plan's starting values.
- `presetdata/params/arcade/jamma-med.json` and `jamma-med-interlace.json`: `ARCADE_MONITOR` 1, with
  `ARCADE_INTERLACE` 0 and 1.
- `presetdata/input/arcade/jamma-med.json` and `jamma-med-interlace.json`. Both share the system
  and the display pipeline, and take the same parameter sets as `jamma-sd`, except for the cutoffs
  and the tube: `disp/tvl-m-450.json` instead of `tvl-a-340.json`.

The first draft used `disp/tvl-a-600.json`, the plan's starting point. In review, 600 TVL was too
fine, and the user changed both presets to 450 TVL.

Deviation: the plan says to start from `disp/arcade-flat`. Both presets use
`disp/arcade-jamma-flat`, the 53% copy that `jamma-sd` uses, so the three JAMMA presets share their
size and shape. The shared `arcade-flat` set is unchanged.

## Checks

- `tests/shader_tests/test_arcade_medium_fit.py` (pure Python, no GPU): for every accepted medium
  source at 320, 512 and 640 wide, from 50 to 62 Hz in 0.5 Hz steps, the send accepts the frame,
  the filter's 512 rows hold the lines, and the output fits 2048 columns. The `framev` scale is at
  least 2 for progressive fields, and the full frame fits 940 rows for interlaced ones. It also
  checks that a progressive 480-line source is rejected on the medium monitor.
  The tightest case is 768 lines interlaced, 320 wide, at 50 Hz: 468.5 lines, a full frame of 937
  rows of 940.
- `tests/test_generators.py` checks that each built preset has the table's profile, monitor and
  interlace values. `tests/test_shader_compilation_presets.py` maps `crt-rgb-med` to the SD RGB
  send.
- The full Python suite without the GPU gate: 504 tests OK, 281 skipped. The sampler tests with
  `SCANLINE_VULKAN_TESTS=1`: 12 OK.
- RetroArch compile with `tests/harness/compile-retroarch.py --system jamma`: both presets pass on
  stable and nightly, with Vulkan and D3D12 (8 of 8).

## Captures

Rendered with the librashader CLI, as the step 4 captures were, into
`var/librashader-test-runs/step5-medium-450/`. Settings: deflection, screen angles and magnetic
correction 0, both sizes 35. `jamma-med` and `jamma-med-interlace` both give the table's result
for all 14 cases.

| Case | Expected | Result | Border aspect error |
| --- | --- | --- | --- |
| `jamma-med` 320x224, 320x240, 384x224 | low p | picture | +0.43%, +0.22%, +0.31% |
| `jamma-med` 512x384 | medium p | picture | +0.34% |
| `jamma-med` 640x480, 800x600, 1024x768 | diagnostic | whole frame magenta | n/a, no picture border |
| `jamma-med-interlace` 320x224 to 512x384 | low p, low p, low p, medium p | picture | +0.22% to +0.43% |
| `jamma-med-interlace` 640x480, 800x600 | low i | picture | +0.22%, +0.10% |
| `jamma-med-interlace` 1024x768 | medium i | picture | +0.17% |

The border is the bounding box of pixels with luminance above 0.3. All picture cases are within 1%.

### Review

The user reviewed the 600 TVL captures: the appearance is correct, and the scanlines are thinner
at medium res, as they should be. The tuned value is the 450 TVL tube above.

A 512x384 progressive capture at size 35 has about 1.9 px per source line, below the 2 px needed
to resolve every line. The review accepts its appearance, so the plan's rule is unchanged.

### Picture size

The measurement captures use size 35 so that the whole border shows. They are much smaller than
the screen on purpose, and they do not show the preset's size. At the default size of 53, low-res
sources fill the screen on `jamma-sd` and both medium presets, and 512x384 slightly overscans on
the medium presets (`var/librashader-test-runs/step5-medium-default/`, rendered with no
overrides). The user reports that R-Type and Bonanza Bros. look correct in RetroArch.

## Not done

- `display-ybr-filter.inc` is not wired (see Filter wiring).
- The medium captures are not yet in `evidence/`. They are added only after acceptance, as the
  step 4 captures were.
