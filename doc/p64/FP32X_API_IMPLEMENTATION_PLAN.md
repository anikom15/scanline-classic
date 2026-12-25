# FP32X API Implementation Plan

Status: **Step 2 implementation and compilation complete; Step 3 remains
open**. The user has accepted the existing Vulkan evidence and visual spot
checks as sufficient for the non-D3D-visual part of evaluation Stage 5.
**D3D12 visual verification remains open; D3D12 numerical verification is out
of scope.** This does not close the independent semantic audit or Stage 6.
See the [evaluation plan](PSEUDO64_EVALUATION_PLAN.md) and
[acceptance criteria](PSEUDO64_ACCEPTANCE.md) for scope and limitations.

## Production policy

- Production source, generated code and packages must contain no native FP64
  or general or bounded FP64 emulation, including renamed helpers and
  fallbacks. Test and host references may retain them outside the package.
- Exact integer arithmetic, generated values, FP32 expansions and compensated
  FP32 are permitted when they implement the accepted domain contract rather
  than emulate binary64.
- Follow the frozen [Stage 4 map](PSEUDO64_STAGE4_MAPPING.md); a deviation
  requires evidence of a real supported case and a user decision. Preserve
  supported presets, UI values, diagnostics and valid fallbacks. Profile 0
  and manual parameter values finer than the UI step are out of scope.
- Famicom's defined domain is SFC modes 1-4 and integer UI offsets. Its
  accepted gate uses exact rational phase and waveform decisions, not legacy
  FP64 equivalence.

## Implementation and acceptance

| Area | Disposition and evidence |
| --- | --- |
| Width and transport | Scalar adjusted widths and timing-send version 1015 are integrated; the [width contract](PSEUDO64_API_IMPLEMENTATION_PLAN.md#width-and-rate-contract) describes fixed and selectable rates. |
| Deskew and filtering | Bounded-offset deskew and compensated sampling are integrated. The approved limits are `2^-20` additional input-sample fraction error for deskew and `2^-24` for the specified SD bandlimit and VGA display fractions; discrete decisions remain exact. See [deskew](PSEUDO64_STAGE4_LENGTH_DESKEW.md) and [sampling](PSEUDO64_STAGE4_SAMPLING.md). |
| Clamp | The user deemed the physical porch-safety evidence sufficient. The [retained PCE test](PSEUDO64_STAGE4_STORAGE_CLAMP.md#retained-timing-send-clamp-safety-check) checked 12,600 windows and 205,800 taps; its synthetic signal and untested cases remain limitations, not blockers to that acceptance. |
| Famicom | The [integer gate](PSEUDO64_STAGE4_FIELD_PHASE.md#accepted-integer-famicom-gate) is integrated; the rational-oracle probe covers 702,720 records. No current preset uses this shader. |
| Presentation, raster and sends | The selected generated fit, bounded raster and scalar transport paths are integrated. Existing GPU tests include real preset and boundary cases, sampled filter outputs and timing textures; they are sampled evidence, not proof of every input. |
| Package | Runtime generation omits the two binary64-reference lookups; the test harness generates them separately. The rebuilt package scan found neither lookup nor reference include in 215 files under `out/shaders`. Named-marker scans do not replace the required semantic audit. |

The most recent GPU-enabled unittest discovery passed **233 tests** on the
NVIDIA RTX 4060 Ti (Vulkan API 1.4.357); Python lint and the strict
shader-lint build passed. These checks do not constitute D3D12 numerical
evidence or an uninterrupted full-preset render.

## Full preset compilation matrix

All **244** assigned preset/system/target cases passed across stable and
nightly Vulkan and Windows D3D12. Conditions, slowest observed startup times,
BIOS retries, compiler investigations and log locations are in the
[compiler report](PSEUDO64_STAGE4_COMPILATION.md#full-preset-compilation-matrix).
Compilation is not a D3D12 visual or numerical test.

## Remaining work

1. **Evaluation Stage 5:** visually verify representative D3D12 output,
   including affected raster/noise and filter paths. Record releases, presets,
   configurations and observations. Do not treat compilation as visual
   verification or require a D3D12 numerical comparison.
2. **Step 3 semantic audit:** inspect production source, generated includes,
   indirect callers and the built package for native FP64 and emulation,
   including renamed equivalents. Preserve test-only reference coverage. Record
   the review and any concrete findings; a marker scan alone is insufficient.
3. **Stage 6:** generalize performance from bounded work, frequency and
   representative isolated probes; record limitations and the feasibility
   decision. Production-pass timing is not required by the evaluation.

The temporary beam mip-count workaround assumes complete mip chains and
should be replaced with `textureQueryLevels` when the upstream RSLC bug is
fixed; see the [compiler investigation](PSEUDO64_STAGE4_COMPILATION.md#post-migration-compilation-and-investigations).
Do not treat that workaround or an untested device as numerical certification.
