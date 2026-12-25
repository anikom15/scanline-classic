# Pseudo64 API Implementation Plan

Status: **Steps 1 and 2 finished; Step 3 in progress and not certified**. The goal
is full RetroArch preset compilation without production native FP64 or FP64
emulation. The frozen [Stage 4 map](PSEUDO64_STAGE4_MAPPING.md) tracks actual
implementation and certification, not a reopened priority search.

The actionable sequence, no-emulation policy and milestone exits are in the
[FP32X handoff](FP32X_API_IMPLEMENTATION_PLAN.md). Numerical acceptance is
defined separately in [acceptance criteria](PSEUDO64_ACCEPTANCE.md).
Historical observations and measurements are retained in the
[Stage 4 report](PSEUDO64_STAGE4_REPORT.md#historical-progress-and-decisions)
and linked evidence.

## Next steps

1. **Step 1: complete.** Identified shipped raster, storage, sampling and
   initial-phase callers have non-P64 production paths; no direct P64
   registrations remain. Focused evidence does not certify full rendering,
   all caller domains or all backends.
2. **Step 2: implementation and compilation complete.** The selected
   deskew, clamp, Famicom and presentation paths are integrated, and the
   build, focused GPU regressions and four-target compilation checks passed.
   The all-preset matrix and its conditions are recorded in the
   [FP32X handoff](FP32X_API_IMPLEMENTATION_PLAN.md#full-preset-compilation-matrix).
   This is not numerical, semantic-audit or rendering certification.
3. **Step 3: close numerical and integration acceptance.** Carry forward every
   unfinished FP32X milestone exit: real caller inventories and bounds;
   deskew, clamp, Famicom and presentation production-path acceptance;
   timing-send producers/readers, full rendering, sampled filter outputs,
   diagnostics and operation-specific criteria; and the semantic audit of
   production, generated and packaged shaders for native FP64 and emulation.
   Run GPU tests against independent references and record device and coverage.
4. **Close compatibility and performance.** Record representative backend
   behavior and performance; resolve failures or report concrete supported
   blockers. Update the frozen map only for actual changes and certification.

Do not silently remove supported behavior or introduce bounded, renamed or
general FP64 emulation, including as a fallback. If an accepted method does
not cover a real supported case or requires substantial redesign, document
it and request a user decision. Test and host references may retain FP64,
but production and packaged shaders may not. Exact multiword integer
arithmetic and compensated FP32 are permitted when they do not emulate FP64.
Timing profile 0 and manual parameter values finer than the UI step are out
of scope; no runtime quantization is required.

## Migration progress

Native FP64 declarations and operations were extracted from production source
and generated runtime code. Deskew's priority-2 bounded-offset candidate,
clamp's priority-0 FP32 candidate and the rational integer Famicom phase/gate
candidate are integrated; production-path and backend acceptance remain open.
The [implementation map](PSEUDO64_STAGE4_MAPPING.md#implemented-production-map)
separates current paths from selected replacements.

Generated presentation fitting and scalar width transport are implemented;
full caller acceptance is open. The build excludes the P64 reference modules,
and lint checks identifiable emulation names; neither substitutes for the
Step 3 semantic audit of the package. Earlier compiler probes include failures
and timeouts, superseded by the recorded final matrix; see the
[historical report](PSEUDO64_STAGE4_REPORT.md#historical-progress-and-decisions)
and [Famicom checkpoint](PSEUDO64_STAGE4_FIELD_PHASE.md#migration-checkpoint).

## Rate-adjusted width implementation

### Width and rate contract

Fixed SD geometry uses generated binary32 widths for 32/16 MHz, rounded
from the original exact profile clock; validate the half-width relationship.
Selectable geometry uses the requested binary32 Hz and separately rounded
nominal-width and clock computation, with minimum width one. Preserve
supported rate selection, profile validation and diagnostics; finite
intermediate overflow is not a reason for FP64 emulation.

Above the clamp, width `W`, exact profile clock `C` and nominal width `N`
imply rational rate `W*C/N`; transported binary32 Hz approximates that rate.
Under the clamp retain the requested rate. Validate clamp boundaries,
operation ordering, underflow and supported ranges. Sampled Vulkan selectable
widths can differ by one ULP from a host correctly-rounded evaluation, so
cross-backend reproducibility and stronger rounding are not certified.
Test the new contract and visible consequences rather than assuming old
exact-rate output is identical.

Legacy paths obtain width/rate from profile lookups. The 11-by-1 timing
texture uses version 1015: record 8 is `(working_width, output_width,
output_effective_hz, 0)`; record 9 contains working storage, packed storage
width, working effective Hz and horizontal frequency; record 7 carries
pixel/carrier data. Producer and reader versions must agree. YC setup
version 4 computes coefficients in its fragment stage; vertex-stage sampled
textures are not viable in RetroArch.

Forward scalar widths without promotion to a software-FP64 representation.
Preserve validity distinctions, IQ's unclamped half-width, fixed SD half-rate
relationships and the distinction between physical clocks and DSP rates.
See the [width evidence](PSEUDO64_STAGE4_PRIORITY_WIDTH.md#rate-adjusted-fp32-width-alternative)
and [current storage disposition](PSEUDO64_STAGE4_STORAGE_CLAMP.md#production-storage-disposition).

## Migration exit criteria

All are required:

1. Production, generated and packaged shaders contain neither native FP64
   nor emulation, including unused helpers and indirect fallback paths.
   Independent test/host references remain usable; semantic review
   complements automated lint and packaging tests.
2. Each supported caller and failure path meets its accepted contract;
   GPU, texture/render, timing-send and generated-code evidence is recorded.
3. Affected shaders and representative complete presets compile on stable
   and nightly Vulkan and Windows D3D12. Record each result; timeouts,
   skipped targets and isolated probes do not count as preset passes.
4. Full-render, numerical compatibility and performance obligations are
   separately documented and met before claiming overall certification.
   The frozen map records actual implementations and the remaining status.
