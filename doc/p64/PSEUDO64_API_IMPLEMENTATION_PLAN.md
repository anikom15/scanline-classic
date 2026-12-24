# Pseudo64 API Implementation Plan

Status: **Step 1 finished; Step 2 in progress and not certified**. The goal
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
2. **Step 2: resolve FP64 barriers.** Execute the
   [FP32X milestones](FP32X_API_IMPLEMENTATION_PLAN.md): integrate deskew,
   clamp and Famicom candidates; validate presentation and dependent
   callers; remove production and packaged FP64 emulation; then run the
   required build, GPU and four-target compilation gates. Stable and nightly
   Vulkan and Windows D3D12 must each compile representative complete
   presets; isolated shader compilation is additional, not a substitute.
3. **Close numerical and integration acceptance.** Validate timing-send
   producers/readers, full rendering, sampled filter outputs, real caller
   bounds, diagnostics and the operation-specific criteria. Run GPU tests
   against independent references and record device and coverage.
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
and generated runtime code, but this is not the final exit: deskew, clamp and
Famicom still use software FP64 emulation. Deskew's priority-2 bounded-offset
and clamp's priority-0 porch-safe candidates are provisional and test-only.
The rational integer Famicom phase/gate candidate is accepted but test-only.
The [implementation map](PSEUDO64_STAGE4_MAPPING.md#implemented-production-map)
separates current paths from selected replacements.

Generated presentation fitting and scalar width transport are implemented;
full caller acceptance is open. Current P64 registration checks do not detect
renamed emulation or establish that reference-only modules are absent from
the package. Earlier compiler probes include failures and timeouts and do
not satisfy the final matrix; see the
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
