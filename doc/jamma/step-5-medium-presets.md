# Step 5: Medium presets

Status: in progress. The sampling core and the filter wiring are done and checked; the medium
presets and captures are not.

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

## Not done

- `display-ybr-filter.inc` is not wired (see Filter wiring).
- `disp/crt-rgb-med`, its parameters, and `arcade/jamma-med` and `arcade/jamma-med-interlace`.
- RetroArch compilation of the medium presets, the 50 to 62 Hz texture fit, and the captures for
  review.

## Notes

- The shift must be exact in binary32 for the fraction to be exact. Dyadic shifts (multiples of a
  quarter sample in the tests) divide exactly by 3, so the floor is exact. Other shifts round as
  binary32 does.
- The plan's "all six ratios" are six monitor and rate combinations that use four distinct ratios.
  The tests cover all four.
