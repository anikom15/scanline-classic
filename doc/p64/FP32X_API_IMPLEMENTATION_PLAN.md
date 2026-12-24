# FP32X API Implementation Plan

Status: **Step 2 in progress; not certified**. This is the implementation
handoff for the frozen [Stage 4 map](PSEUDO64_STAGE4_MAPPING.md) and
[Pseudo64 plan](PSEUDO64_API_IMPLEMENTATION_PLAN.md#next-steps). Deskew and
clamp candidates are provisional; the Famicom integer candidate is accepted.
None is integrated and certified. Historical evidence is linked below.

## Production policy

- Remove **all native FP64 and FP64 emulation** from production shaders,
  generated runtime code and packaged shaders. This includes general or
  bounded software implementations, binary64 rounding or operations
  reproduced with limbs, renamed helpers, FP32X wrappers, dispatch branches
  and fallbacks. Avoiding `P64Real` or `double` alone is not sufficient.
- Ordinary bounded integer arithmetic, exact multiword integer carrier ticks,
  precomputed data, FP32 expansions and compensated FP32 are permitted when
  they implement the accepted domain contract rather than emulate binary64.
  Host tooling and independent test-only FP64/emulation references may remain,
  but must not be included in the production shader package.
- Follow the selected frozen candidates; do not reopen the Stage 4 priority
  search. If a candidate cannot cover a supported real-preset/UI case, or
  requires substantial redesign, document the concrete case and request a
  user decision before deviating. Do not silently drop behavior, use an
  emulation fallback, or justify one with hypothetical inputs.
- Timing profile 0 and manual values finer than the UI step are out of scope.
  Preserve actual presets, valid UI values, reachable runtime states,
  diagnostics and defined invalid-input behavior; do not quantize input just
  to enforce the evaluation boundary. Famicom has no shipped preset: its
  defined evaluation domain is SFC modes 1-4 and integer UI offsets.

## Milestone 1: establish the caller inventory

1. Trace deskew, clamp, Famicom and presentation through direct and
   transitive source, generated code, timing sends, texture consumers and
   packaged shaders. Record supported domains, failure propagation and tests.
2. Audit P64 includes and `fp32x-scaling.inc` for existing emulation; the
   absence of direct P64 registrations is not evidence that it is absent.
   Record the test/reference dependencies before replacing helpers.

**Exit:** each replacement has identified production callers, bounds and
independent tests; uncovered supported cases are escalated, not worked around.

## Milestone 2: integrate deskew

Integrate the test-only [priority-2 bounded-offset candidate](PSEUDO64_STAGE4_LENGTH_DESKEW.md#post-handoff-bounded-offset-candidate)
through `contract_hsync_sample_offset` and its RGB/YBR display and YCC
frame callers. Retain the Kaiser FIR. Handle zero, field edges, exceptional
and alternating lines, debug bypass, malformed states and timing transport.
Propagate failures explicitly; do not return a success-shaped zero.

Compare production sampling with the same sampler using an independent
binary64/rational deskew reference. Additional fraction error must be at most
`2^-20` input samples; tap origins, nearest selections, field bounds,
validity and bypass must match exactly. Cover real SD presets and fitting VGA
UI rates, texture taps and filtered output. Preserve the separate `2^-24`
SD-bandlimit and VGA display fraction allowances; deskew does not replace them.

**Exit:** production-caller GPU regressions pass these conditions and supported
bounds and diagnostics are established. The existing RN64 limb residual is
neither an oracle nor an acceptable production fallback.

## Milestone 3: integrate clamp

Implement the provisional [priority-0 FP32 candidate](PSEUDO64_STAGE4_STORAGE_CLAMP.md#frozen-clamp-disposition)
in the shared clamp path. Preserve field/line intersections, bypass, valid
windows and diagnostics. AGC remains a consumer, but is out of scope for
choosing or evaluating the clamp disposition.

Use an independent physical safety oracle on real preset/UI states. Every
averaging tap must be in the appropriate non-sync blanking region, outside
active video and border; valid supported cases must not produce empty
windows. Check normal and vertical-sync regions, current and previous lines,
alternating/exceptional lines, shortened windows and data-length bounds.
Exercise actual sampled textures and timing-send input. FP64 endpoints may
differ; use them to characterize differences, not as the acceptance target.

**Exit:** production-path GPU tests establish porch safety and the required
window/diagnostic behavior. Replace obsolete exact-endpoint assertions with
contract tests without dropping in-scope coverage.

## Milestone 4: integrate Famicom integer phase and gate

Integrate the [accepted integer candidate](PSEUDO64_STAGE4_FIELD_PHASE.md#accepted-integer-famicom-gate)
in `famicom-special`, replacing the local binary64-emulating phase path.
Its target is exact rational phase and discrete waveform decisions for SFC
modes 1-4 and integer UI offsets, not legacy FP64 bits or gate equivalence.
Keep supported PAL inversion, forced PAL, monochrome and field selection.

The test-only probe passed 702,720 records against an independent JSON-derived
rational oracle, including all 360 phase degrees and 1,536 color/emphasis/gate
combinations. It does not exercise the complete production shader. Carry
its modulo-period and 30-degree gate semantics into the actual raster and
texture path; validate vertex/fragment transport, active boundaries, field
parity, large frame counts and rendered waveform against the oracle.

**Exit:** production-path GPU and texture/render tests pass for the defined
domain, and the old Famicom FP64-emulating helpers have no runtime callers.

### Famicom carrier correction

The current limb implementation's PAL selector was corrected to recognize
the SFC `(5, 24)` ratio. This fix and earlier isolated compiler observations
are recorded in the [field-phase evidence](PSEUDO64_STAGE4_FIELD_PHASE.md#migration-checkpoint);
they are not certification of the replacement.

## Milestone 5: validate presentation and dependent contracts

Validate generated presentation fitting, its fallback scan and IDE
declarations with actual RGB/YCC callers, fields, descriptors, fit
thresholds and invalid inputs. Verify timing-send producers/readers,
version-1015 payloads, mixed/malformed records and the PC Engine send
pipeline. Preserve other established sampling, raster, storage and phase
contracts and their explicit tolerances.

Retain `fp32x_ceil_product`, `fp32x_ceil_scaled`, expansions and compensated
sampling while their source or generated callers need them. `ceil_scaled`
computes a mathematical ratio ceiling, not separately rounded FP64; do not
remove it merely because RN64 emulation is prohibited.

**Exit:** relevant focused GPU, generator and caller tests pass, including
exact threshold and invalid-input decisions, without regressing existing
consumer contracts.

## Milestone 6: remove emulation and prevent packaging

After replacing their last callers, remove the deskew/clamp RN64 helpers and
Famicom-only emulation primitives; specifically reassess
`fp32x_scaled_residual_rn64` and `fp32x_ceil_sum_scaled_rn64`. Trace their
shared limb primitives and Famicom callers before removing those dependencies.
Preserve independent FP64 oracles and P64 references in test/host scope.
Relocate them or change the build copy rules so emulation modules and
generated emulation are absent from the production package, including unused
packaged includes.

Audit source, generated output, direct and transitive imports and the actual
built package for native FP64 and emulation, including renamed equivalents.
Update lint/tests to catch identifiable reintroductions and verify packaging;
the existing P64-name/registration check cannot prove semantic absence. A
manual semantic audit remains required; no naming convention is an exemption.

**Exit:** no production or packaged FP64 emulation or native FP64 remains;
test/host references still work, legitimate integer and FP32 callers remain
intact, and enforcement plus the semantic audit are documented.

## Milestone 7: final validation and handoff

Run focused independent GPU regressions for every changed family, full
relevant test discovery (`python -m unittest discover -s tests -p "test_*.py" -v`),
`python scripts\lint_py.py`, and
`python build.py --lint-shaders --strict-structure`. Test generated code and
the resulting package, not only shader source. Record reference hardware,
coverage, bounds and observed maxima; skipped tests are not passes.
For Vulkan tests on Windows, configure the Vulkan SDK and its `Bin` on `PATH`,
and set `SCANLINE_VULKAN_TESTS=1` and `PYTHONPATH=tests`. The existing
`test_preset_bounded_offset_deskew_sampling` and
`test_all_preset_automatic_presentation_fitting` are starting points, not
substitutes for the production-path coverage specified above.

Compile affected shader families **and representative complete presets**
on each of stable Vulkan, stable Windows D3D12, nightly Vulkan and nightly
Windows D3D12. Compile the packaged Famicom shader separately because no
current preset uses it. Record exact targets and outcomes; failures and
timeouts are not passes, and isolated compilation is not full-preset success.
The Step 2 compilation exit requires all four full-preset targets to pass.
GPU numerical testing and full rendered-output/performance acceptance remain
separate from compilation.

**Exit:** all milestone exits and the four-target gate pass; update the
frozen map with actual implementations, evidence and remaining certification.
If blocked, report the concrete supported case, failed command or backend
and its outcome; do not declare completion.
