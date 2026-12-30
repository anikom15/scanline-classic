# Pseudo64 API Implementation Plan

Status: **Steps 1 and 2 complete; Step 3 remains open** for the separate
semantic audit. Evaluation Stages 1-5 are complete by disposition; the
unperformed D3D12 visual check is not a remaining Stage 5 gate. D3D12
numerical verification is out of scope. The [FP32X handoff](FP32X_API_IMPLEMENTATION_PLAN.md)
is the current source for policy, evidence and remaining work; the
[evaluation plan](PSEUDO64_EVALUATION_PLAN.md) tracks Stage 6 performance.

## Next steps

1. **Step 1 complete:** shipped raster, storage, sampling and initial-phase
   callers use non-P64 production paths; direct P64 registrations are gone.
2. **Step 2 complete:** the selected candidates are integrated and the
   [four-target compilation matrix](PSEUDO64_STAGE4_COMPILATION.md#full-preset-compilation-matrix)
   passed. Compilation does not prove D3D12 numerical or visual behavior.
3. **Step 3 open:** complete the semantic audit of production, generated and
   packaged shaders, including renamed or indirect emulation. This audit is
   separate from the completed evaluation stages and outside Stage 6.
4. **Stage 6 open:** determine whether native FP64 improves runtime or
   compile-time performance over production FP32X in production use cases only;
   see the [evaluation plan](PSEUDO64_EVALUATION_PLAN.md#stage-6-performance-comparison).

## Migration progress

Native FP64 and the selected deskew, clamp, Famicom and presentation barriers
were replaced by the mapped non-emulating paths. The package excludes P64
reference modules; the clock and storage-factor reference lookups are generated
only for tests. The [implementation summary](FP32X_API_IMPLEMENTATION_PLAN.md#implementation-and-acceptance)
links current evidence; the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md) is a
historical snapshot rather than current certification.

## Rate-adjusted width implementation

### Width and rate contract

Fixed SD geometry uses generated binary32 widths for 32/16 MHz, rounded
from the original exact profile clock. Selectable geometry uses the requested
binary32 Hz and separately rounded nominal-width and clock computation, with
minimum width one. Preserve rate selection, profile validation and diagnostics.

Above the clamp, width `W`, exact profile clock `C` and nominal width `N`
imply rational rate `W*C/N`; transported binary32 Hz approximates that rate.
Under the clamp retain the requested rate. Sampled Vulkan selectable widths
can differ by one ULP from a host correctly-rounded evaluation; do not infer
cross-backend bit reproducibility.

Legacy paths use profile lookups. The 11-by-1 timing texture uses version
1015: record 8 is `(working_width, output_width, output_effective_hz, 0)`;
record 9 contains working storage, packed storage width, working effective Hz
and horizontal frequency; record 7 carries pixel/carrier data. Producer and
reader versions must agree. YC setup version 4 computes coefficients in its
fragment stage; vertex-stage sampled textures are not viable in RetroArch.

Forward scalar widths without software-FP64 promotion. Preserve validity,
IQ's unclamped half-width, fixed SD half-rate relationships and the
distinction between physical clocks and DSP rates. See
[width evidence](PSEUDO64_STAGE4_PRIORITY_WIDTH.md#rate-adjusted-fp32-width-alternative)
and the [storage disposition](PSEUDO64_STAGE4_STORAGE_CLAMP.md#production-storage-disposition).
