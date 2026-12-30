# Pseudo-FP64 Stage 1: Profile Phase

This reference preserves the scope, implementation approach, and findings for
stage 1 of the [evaluation plan](PSEUDO64_EVALUATION_PLAN.md). Detailed
measurements and reproduction commands are in the
[compatibility report](../RETROARCH_NIGHTLY_COMPATIBILITY.md#generated-profile-phase-experiment).

## Scope and implementation

Stage 1 supports integral field-clock counts. Non-integral field clocks are
out of scope, as is interlace for profiles that do not support it; PC Engine
does not interlace. Fractional carrier frequencies and phase ratios remain in
scope. Non-normalized stored phase is a design defect, not a behavior to
preserve. A generator fallback that copies progressive values is not evidence
that a profile supports interlace.

1. **Construct profile inputs on the GPU.** Replace the host-supplied field
   clocks, field order, and reduced carrier ratio with a double-free path from
   a generated profile representation. Handle fixed-clock and carrier-relative
   profiles, including receiver overrides, decimal-tick conversion, GCD
   cancellation, and checked bounded integer operations. Do not assume RSLC
   supports `umulExtended`.
2. **Compute phase.** Combine the integer-field phase and positive or negative
   initial offset with sufficient precision before final rounding and wrapping.
   Preserve frame-zero anchoring, field order and parity, zero-carrier behavior,
   and legacy mode. Normalized phase `0.0` and `1.0` are equal even though
   their floating-point bits differ.
3. **Check errors.** Exercise invalid profile, clock, carrier and receiver
   inputs, including invalid overrides and bounded-product failures. Unsupported
   scan modes and non-integral field clocks are not stage 1 requirements.
4. **Validate.** Execute the actual FP64 contract and double-free candidate on
   Vulkan against independent timing-profile JSON expectations. Cover supported
   modes and scans, both field orders, fixed and relative clocks, receiver
   overrides, offsets, frame-count boundaries and adversarial cases. Report
   bit differences and circular error separately; the phase acceptance bound
   is one degree.
5. **Compatibility and cost.** Verify FP64-free SPIR-V, use focused
   stable/nightly Vulkan and Windows D3D12 compilation probes when permitted,
   and measure representative and bounded-loop costs. Compilation does not
   establish D3D numerical equivalence.

## Findings and follow-up

The test-only generated-profile candidate constructs integer-field phase and
receiver ratios on the GPU, including cross-cancellation and checked products,
and combines phase and offset using a three-float expansion. The stage 1 test
implementation is complete for the sampled Vulkan evaluation; it is **not a
production replacement or complete compatibility validation**. Its test
representation is derived from JSON and validated with the production
generator, not the existing double-valued profile interface.

Finite binary32 offsets are normalized into `[-180, 180]`; phase `0.0` and
`1.0` compare equal. Compare both the exact physical oracle and the FP64
procedure supplied the normalized offset, while reporting differences from
the existing unnormalized FP64 procedure. Normalization can correct erroneous
legacy results for enormous offsets where FP64 arithmetic loses phase.

- The candidate's 11,132 sampled profile, receiver, offset, and wrap cases
  satisfy the one-degree bound on the tested GPU; this is not exhaustive proof.
  The shared legacy and current UI permits `-180..180`, with zero unchanged.
  Focused tests also compare equivalent legacy offsets in `(180, 360]`.
- The UI range does not itself normalize stored values or shader inputs.
  Inventory phase storage and transport, define and enforce bounded
  representations, normalize finite external values, and handle nonfinite
  values explicitly. Texture-backed transport remains part of stage 3.
  No forward-compatible presets from an official release exist, so a legacy
  preset migration tool is out of scope. If older settings are converted, use
  bounded equivalents.
- Tiny *normal* offsets with zero phase use integer rounding, including
  subnormal output. On the tested GPU, subnormal input offsets are flushed in
  both the FP64 reference and candidate even when the exact oracle is nonzero.
  Other drivers' compensated arithmetic and subnormal behavior are out of
  scope for stage 1; the measured bound is not a cross-device guarantee.
- Near cancellation, FP64 and the exact physical oracle can differ in non-wrap
  bits. Zero and one are equal phase values; bit reports are diagnostic.
  The production `carrier_phase` helper canonicalizes the endpoint before
  arithmetic. Vulkan tests verify identical outputs from it and the production
  modulation and trace helpers. Texture-backed transport and full consumer
  procedures still require stage 3 testing.
- Extend invalid-input comparisons where the GPU profile lookup cannot
  represent malformed generated data, and exercise the real production
  profile representation once a double-free replacement exists.
- The final generated-profile phase candidate, including its normalization
  and tiny-offset branches, compiled in focused stable/nightly Vulkan and
  Windows D3D12 RetroArch probes; see the
  [stage 4 compiler matrix](PSEUDO64_STAGE4_COMPILATION.md#candidate-compiler-matrix).
  The production carrier endpoint fix has not been compiled by those probes.
  Generalize worst-case loop behavior after migration; existing timestamps
  are isolated compute dispatches, not real-pass measurements.

Open questions: do the full timing-texture pipelines preserve endpoint
equivalence, and what are the costs in real passes? Does the production
endpoint fix compile on all four targeted RetroArch paths? Other drivers'
arithmetic and subnormal behavior remain unverified but are out of scope for
stage 1.
