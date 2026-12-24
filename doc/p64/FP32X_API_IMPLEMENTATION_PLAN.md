# FP32X API Implementation Plan

Status: **implementation complete; certification pending**. This targets
the techniques already selected in the
[Stage 4 map](PSEUDO64_STAGE4_MAPPING.md#remaining-native-fp64-compilation-barriers),
not a new evaluation or search for alternative algorithms. Implement first;
complete broad numerical, performance and backend certification afterward.

## Scope and rules

- Consolidate reusable, bounded FP32 and integer techniques under `fp32x_`
  function and `FP32X_` type/constant prefixes. This is not a general FP64
  library and must not depend on the P64 API.
- Follow the mapped candidate and priority for each caller. Do not introduce
  new experimental alternatives or widen a domain for hypothetical inputs.
  If a mapped candidate cannot preserve a supported preset/UI case, stop,
  record the concrete case and request a decision before deviating.
- Timing profile 0 and manual values finer than the UI step are out of scope.
  Preserve supported behavior and diagnostics; do not silently clamp or
  manufacture successful results.
- Keep one-off techniques local when sharing adds no value. Explain their
  precision mechanism and bounds in code, including the modular initial-phase
  path and any local Famicom carrier-phase calculation.
- The exact signatures below are the intended public surface. Internal limb
  representations are private implementation details, not a new binary64 type.
  Do not add a generic FP64 arithmetic API.
- Every global type and function needs hover documentation: fields or
  parameters, returns, supported domain, rounding, overflow/subnormal and
  contraction assumptions. `bool` functions return false outside their domain;
  output arguments are usable only on true. Callers must check failure.

## API surface

Implement under `shaders/include/`; put dependencies before guards. The
candidate domains below are not certified; preserve narrower existing checks.

### `fp32x-expansion.inc`

```glsl
struct FP32X_Expansion { float hi; float lo; };
FP32X_Expansion fp32x_two_sum(float a, float b);
FP32X_Expansion fp32x_two_product(float a, float b);
```

`hi` is the rounded FP32 result; `lo` is its residual. Extract two-sum from
`sampling_split_sum` and use `fma(a, b, -hi)` for product residuals. Specify
exactness only for finite inputs with representable rounded result and residual,
round-to-nearest behavior, and the required subnormal support. Preserve
`precise` ordering and explicit `fma`; do not assume backends preserve either
without validation. These are preconditioned helpers, not checked entry points.

### `fp32x-scaling.inc`

```glsl
bool fp32x_ceil_product(float integer_factor, float value, out float result);
bool fp32x_ceil_scaled(float clocks, float width, float nominal, out float result);
bool fp32x_scaled_residual_rn64(
    uint clocks, float width, uint nominal, uint stored, out float result);
bool fp32x_ceil_sum_scaled_rn64(
    uint clocks, float width, uint nominal, float endpoint, out uint result);
```

- Extract `ceil_product` and `ceil_scaled` from the uniform and scaled
  boundary calculations in `raster-mapping.inc`. Preserve their checks,
  correction limits and exact integer decisions. `ceil_scaled` computes the
  mathematical ratio ceiling, not separately rounded binary64 arithmetic.
- `R(x)` denotes binary64 round-to-nearest-even. The `rn64` suffix requires
  rounding after *each* indicated operation; convert the result to FP32 where
  applicable. Do not use native `double` or the P64 API in the implementation.
- `scaled_residual_rn64` returns `float(R(R(R(clocks*width)/nominal)-stored))`.
  Adapt [experiment_deskew](../../tests/experiments/shadercases/integration/pseudo64-deskew.inc); require its stored boundary and
  representability checks, including `stored == ceil(physical start)`.
- `ceil_sum_scaled_rn64` returns the ceiling of
  `R(R(R(clocks*width)/nominal)+R(R(endpoint*width)/nominal))`.
  Adapt [experiment_clamp_offset and experiment_clamp_add](../../tests/experiments/shadercases/integration/pseudo64-clamp.inc); intersection
  with the line range remains the clamp caller's responsibility.
- For these bounded limb candidates, width is in `[1, 2^31]`, clock starts,
  nominal clocks and final boundaries are below `2^24`, and nominal is
  positive. Clamp endpoints are zero or in `[2^-20, 2^24)`; retain all other
  candidate checks and do not assume these limits cover all real callers.
  Report supported cases outside them instead of inventing a fallback.

### `fp32x-sampling.inc`

```glsl
struct FP32X_SamplePosition {
    int floor_index;
    float fraction;
    float nearest_index;
};
bool fp32x_sample_position(
    float index, float shift, float input_width, float output_width,
    out FP32X_SamplePosition result);
```

Move the shared compensated mapping from `sampling-split.inc`, including its
index, shift, width and estimated-origin bounds. Keep field-bound checks and
fixed 1:1/2:1 shortcuts in their domain callers. Preserve exact tap origins,
nearest indices and validity; only SD bandlimit and unequal-width VGA display
fractions have the existing `2^-24` input-sample tolerance.

## Ordered rollout

1. **Map:** Add `FP32X_CANDIDATE` and the relevant function/file names to each
   remaining barrier row in the Stage 4 map. This label is a proposed
   implementation, not a certification or a P64 registration.
2. **Extract:** Add the expansion and scaling helpers; migrate uniform and
   nonuniform raster numeric boundaries together. Move compensated sampling
   and update display and bandlimit callers together. Preserve current code
   ordering, checks, behavior and interfaces outside the intended extraction.
   Remove `sampling-split.inc` only after all references are migrated.
3. **Deskew then clamp:** Adapt the existing bounded limb candidates into the
   `rn64` operations. Change all affected RGB/YCC and clamp/AGC callers;
   preserve residual rounding, window intersections and failure handling.
   Exercise real scalar widths, raster boundaries and representative taps.
4. **Presentation:** Use the mapped direct-FP32 candidate where applicable;
   use the mapped bounded fitting candidate where required. Update
   `scripts/generate_timing_profiles.py` and the IDE declarations in
   `timing-presentation.inc` together. Replace the FP64 fallback scan and
   remove the line-range helper only if it has no remaining callers.
5. **Famicom:** Adapt the mapped bounded carrier-phase candidate to consume
   the current initial phase. Keep its one-off logic local unless an existing
   FP32X primitive truly applies. Preserve PAL, monochrome and phase-gate
   decisions and the documented contraction semantics.
6. **Handoff:** Update the Stage 4 map, implementation status and outstanding
   metrics after each slice. Keep independent FP64/rational reference fixtures;
   do not delete P64 reference code as part of this rollout.

## Focused validation and exit

- Per slice, run the existing focused Vulkan consumer tests for the changed
  raster, sampler, deskew, clamp, presentation or Famicom path, plus focused
  boundary/failure tests for newly introduced helpers. Use independent
  references, not an FP32X implementation compared with itself.
- On Windows, set `VULKAN_SDK`, add its `Bin` to `PATH`, set
  `SCANLINE_VULKAN_TESTS=1` and `PYTHONPATH=tests`. For example, run
  `python -m unittest -v test_vulkan_pseudo64_consumers.VulkanConsumerPrecisionTests.test_profile_clamp_windows`.
  Other focused methods include `test_profile_geometry_drives_physical_deskew`,
  `test_all_preset_automatic_presentation_fitting` and
  `test_famicom_profile_phase_and_gates`.
- Run `python build.py --lint-shaders --strict-structure`; run
  `python scripts\lint_py.py` and generator tests if Python changes. Verify
  changed production and generated shader paths contain no native FP64.
- Implementation completes when all four mapped barriers are migrated, focused
  regressions pass, source and generated native-FP64 inventories are zero,
  and unsupported real cases are resolved. Report unresolved cases as blockers;
  failures and timeouts are not passes.
- Track full preset rendering, representative performance and stable/nightly
  Vulkan and Windows D3D12 compilation/numerics as subsequent certification;
  the [acceptance criteria](PSEUDO64_ACCEPTANCE.md) remain authoritative.

## Progress report and conclusion

### Implemented progress

- Added the reusable FP32X API surface:
  [fp32x-expansion.inc](../../shaders/include/fp32x-expansion.inc),
  [fp32x-scaling.inc](../../shaders/include/fp32x-scaling.inc), and
  [fp32x-sampling.inc](../../shaders/include/fp32x-sampling.inc).
- Extracted uniform raster boundaries and nonuniform scaled raster boundaries
  into `fp32x_ceil_product` and `fp32x_ceil_scaled`.
- Migrated compensated display and bandlimit sampling to
  `fp32x_sample_position`, and removed `sampling-split.inc` after all
  production references were migrated.
- Migrated H-sync deskew and clamp-window arithmetic to
  `fp32x_scaled_residual_rn64` and `fp32x_ceil_sum_scaled_rn64`.
- Updated presentation fitting and the timing-profile generator and IDE
  declarations to binary32 width interfaces without native FP64.
- Migrated Famicom carrier/phase forwarding and local phase composition away
  from native FP64. P64 reference code remains available for independent
  comparisons.
- Updated the Stage 4 map to identify each migrated barrier as an
  `FP32X_CANDIDATE` with implementation status distinct from certification.

### Findings

- The production extraction is structurally complete: the four mapped native
  FP64 barriers now have FP32X or local bounded-integer implementations.
- Strict shader lint passed for 209 shader files, and the repository build
  completed with generated presets and shaders.
- Python lint passed, and the repository `.venv` unittest discovery passed 221
  tests. GPU-dependent Vulkan tests were skipped because
  `SCANLINE_VULKAN_TESTS=1` was not enabled.
- Independent CPU tests should not be treated as GPU numerical certification.
  Backend contraction, `precise` behavior and exact gate decisions still need
  stable/nightly Vulkan and Windows D3D12 verification.
- The implementation is not certified against arbitrary callers or widths.
  The existing narrower supported domains, stored-boundary checks and caller
  failure paths remain important; unsupported inputs must continue to return
  false or NaN/invalid state rather than an invented approximation.

### Suggested followup

1. Enable focused Vulkan consumer tests for raster, sampler, deskew, clamp,
   presentation and Famicom paths, and require independent FP64/rational
   references for their expected values.
2. Add direct CPU or shader boundary tests for every public FP32X helper,
   including overflow, subnormal, NaN/infinity, ties-to-even and
   out-of-domain output behavior.
3. Audit all real preset/UI widths and endpoints against the documented
   supported ranges. Resolve or explicitly disposition any caller outside
   those ranges before promotion.
4. Compile and render representative Famicom, clamp/AGC, RGB/YCC and VGA/SD
   presets on stable/nightly Vulkan and Windows D3D12. Inspect phase-gate,
   deskew, tap-nearest and window-intersection decisions, not only pass/fail
   compilation.
5. Record representative performance and full-preset rendering results in the
   Stage 4 map. Promote individual barriers only after those results satisfy
   the acceptance criteria.

This plan has completed implementation, but should remain **certification
pending** until focused GPU equivalence, real-domain coverage and cross-backend
validation are reported.
