# Pseudo-FP64 Evaluation Plan

Determine whether 32-bit shader arithmetic can replace production FP64 without
unacceptable behavioral or performance changes. Stage 4 is a frozen
historical handoff. The current [FP32X plan](FP32X_API_IMPLEMENTATION_PLAN.md)
prohibits production FP64 and FP64 emulation; historical proposals do not
override it. The [acceptance criteria](PSEUDO64_ACCEPTANCE.md) define the
operation-specific contracts and current status.

## Status and remaining work

| Stage | Disposition |
| --- | --- |
| 1-3 | Historical phase, width, raster and timing-send studies: [stage 1](PSEUDO64_STAGE1_REPORT.md), [stage 2](PSEUDO64_STAGE2_REPORT.md), [stage 3](PSEUDO64_STAGE3_REPORT.md). Scalar rate-adjusted widths now supersede the former three-component transport. |
| 4 and 4.5 | Frozen conditional handoff; the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md) indexes the evidence and the [priority map](PSEUDO64_STAGE4_MAPPING.md) preserves historical proposals. |
| 5 | Existing Vulkan numerical evidence, compilation and visual spot checks are **deemed sufficient**, within the accepted scope and limitations. **D3D12 visual verification remains open.** D3D12 numerical verification is out of scope. |
| 6 | Open: generalize performance and publish the final feasibility decision. |

Stage 5 acceptance is not proof of every input, device or backend. Compilation
does not establish numerical equivalence or visual correctness. The separate
Step 3 semantic audit of production, generated and packaged shaders remains
open; the package marker scan alone cannot close it.

## Evaluation scope and method

- Base domains on actual shipped presets, reachable UI ranges and runtime
  states. A packaged shader without a preset needs a justified domain:
  Famicom uses SFC modes 1-4. Profile 0, debug settings, malformed or
  hypothetical inputs and manual values finer than the UI step are outside
  evaluation scope. Preserve reachable zero and fallback semantics; do not
  quantize inputs to enforce the scope.
- The minimum supported nonzero signal frequency is **1 kHz**, not a
  quantization step; retain finer precision above it, including fractional-Hz
  profile values. Zero may select a documented fallback or disable a carrier.
- Avoid or gate subnormals where practical without assuming that all devices
  flush or preserve them. Phase tests include zero, wrap and subnormal
  transitions; discrete gates and raster boundaries have separate criteria.
- Use real Vulkan GPU execution and independent JSON-derived oracles for
  numerical evidence. The reference GPU is NVIDIA RTX 4060 Ti, Vulkan API
  1.4.357; numerical behavior on other GPUs and D3D12 is outside this
  evaluation. Texture and fragment claims require real resources and stage
  transitions, not buffer-only stand-ins.
- Record domains, counts, seeds, observed maxima, counterexamples and
  limitations. A sampled pass is not universal proof. Missing tools,
  capabilities and reference results must fail explicitly.
- Keep evaluation-only tests in `tests/experiments/`, shared GPU adapters in
  `tests/harness/`, and generated test data under `var/`. Run focused tests;
  preserve meaningful evidence and coverage when retiring experiments. See
  the [Vulkan test plan](../VULKAN_SHADER_TEST_PLAN.md#coverage-priorities).

## Stage 4.5: code-change priority mapping

The historical [priority map](PSEUDO64_STAGE4_MAPPING.md) identifies
occurrences, callers, proposed changes, domains, viable methods or fallbacks,
and priority dispositions. Mapping, production integration and acceptance are
distinct. The [priority framework](PSEUDO64_PRIORITY_FRAMEWORK.md) explains
the bounded candidate space and evidence vocabulary; the
[Stage 4 report](PSEUDO64_STAGE4_REPORT.md) preserves the historical
coverage accounting. Unassessed proposals are not evidence of acceptance,
and historical FP64-emulation fallbacks are prohibited in production.

## Stages 5 and 6: post-migration

For Stage 5, complete and record the remaining representative D3D12 visual
check; the numerical test scope does not include D3D12. Contraction, rounding
and subnormal assumptions on the Vulkan reference are not claims about D3D12.
See the [compiler report](PSEUDO64_STAGE4_COMPILATION.md) for matrix
conditions and the [FP32X plan](FP32X_API_IMPLEMENTATION_PLAN.md#remaining-work)
for the separate semantic audit.

For Stage 6, describe bounded per-invocation work and execution frequency,
use representative isolated comparisons where useful, and state scaling and
loop limitations. Do not infer real-pass timing from isolated probes or
require production-pass measurements. Publish the decision with evidence,
remaining limitations and the temporary beam workaround.
