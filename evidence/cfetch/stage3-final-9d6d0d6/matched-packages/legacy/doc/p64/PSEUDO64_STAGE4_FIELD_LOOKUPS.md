# Pseudo-FP64 Stage 4: Field and Carrier Lookups

Part of the [field and phase study](PSEUDO64_STAGE4_FIELD_PHASE.md).
Historical evidence; see [current status](FP32X_API_IMPLEMENTATION_PLAN.md).

### Precomputed subframe field rate

Production `contract_subframe_field_rate` now uses the generated
`timing_profile_subframe_field_rate_bits` lookup for catalog modes with
integral field-clock counts and subframes 1-16. The generated table selects
JSON-derived, separately rounded binary32 rates by mode, selected field clock
and subframe count. The profile-0 legacy-rate branch and its input are removed.
Generated-mode counts outside 1-16 and missing lookup data
return NaN; the former general P64 fallback is removed. RetroArch's
`settings/settings_def_video_sync.h` declares the shader-subframe UI range as
1-16, and the actual callers use that setting or the constant 1.

The RTX 4060 Ti [GPU regression](../../tests/test_vulkan_pseudo64_consumers.py)
compares the production lookup, contract and an independently rounded oracle
for 3,904 documented profile/height/frame/field/subframe records.
Its coverage assertion verifies all 736 distinct catalog
`(mode, field clocks, subframes)` combinations, including both scan and
field choices where their clocks differ. All matched bit-for-bit. The
[priority audit](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md#subframe-field-rate-resolution)
explains why this finite enumeration covers the selected domain.

The existing 9,516-record FrameV/phosphor caller regression also passed with
the precomputed rates substituted; it remains a sampled compute comparison,
not a full-pass or feedback-texture test. The production contract compute shader
and generated lookup compile and execute on the Vulkan test device with no
FP64 operations in the candidate shader. The previously documented isolated
RetroArch matrix applies to the experimental probe, not to the current
production include; production RetroArch compilation and D3D12 numerical
equivalence remain open.

### Famicom carrier lookup

The [FP64-free lookup](../../tests/experiments/shadercases/integration/pseudo64-famicom-phase.inc)
used by the phase candidate returns the separately rounded carrier bits for
each SFC mode. A focused [GPU regression](../../tests/test_vulkan_pseudo64_consumers.py)
compares all four actual production divisions and lookup results with an
independently JSON-derived binary64 oracle. The finite carrier domain and
selected lower-priority dispositions are described in the
[priority audit](PSEUDO64_STAGE4_PRIORITY_CONSUMERS.md#famicom-carrier-per-clock-resolution).

For the direct binary32 control, 34,656 cases span all four modes, integer
UI offsets -180 through 180 degrees and 24 first-active-line samples at
height 224, frame/field zero and debug off. The control uses the production
phase function and compares the gate against the original binary64 carrier.
On the RTX 4060 Ti, 300 gate results differ, all in mode 2; for offset -180
and sample 24805 the original gate is 0 and the control gives 11. This is a
compute-buffer arithmetic comparison, not a texture-backed fragment test.

The isolated carrier lookup contains no FP64 SPIR-V and compiled on stable
and nightly RetroArch with Vulkan and Windows D3D12 (4/4). These results
establish the carrier lookup on the finite intended domain, not complete
phase, gate or waveform acceptance, and D3D12 numerical execution was not
tested.

The fragment experiment currently recalculates profile phase and geometry per
fragment. The scaled-product helper has bounded 24-bit product and
normalization loops and up to 52 quotient iterations; the new subtraction
adds at most 56 alignment and 56 normalization shifts, and the fractional
conversion adds at most 53 normalization and 23 mantissa steps. These bounds
exclude the stage 1 phase and geometry-search work and are not real-pass
timings; moving shared work out of fragments is a migration/performance task.
