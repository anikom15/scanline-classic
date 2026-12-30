# Pseudo-FP64 Evaluation Plan

Stages 1-5 are complete. Stage 6 is limited to determining whether native FP64
can improve runtime or compile-time performance over production FP32X, using
production use cases only. Stage 4 is a frozen historical handoff. The current
[FP32X plan](FP32X_API_IMPLEMENTATION_PLAN.md) prohibits production FP64 and
FP64 emulation; this performance evaluation does not change that policy. The
[acceptance criteria](PSEUDO64_ACCEPTANCE.md) record the operation-specific
contracts and evidence boundaries.

## Status and remaining work

| Stage | Disposition |
| --- | --- |
| 1-3 | Complete: historical phase, width, raster and timing-send studies: [stage 1](PSEUDO64_STAGE1_REPORT.md), [stage 2](PSEUDO64_STAGE2_REPORT.md), [stage 3](PSEUDO64_STAGE3_REPORT.md). Scalar rate-adjusted widths now supersede the former three-component transport. |
| 4 and 4.5 | Complete and frozen: the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md) indexes the evidence and the [priority map](PSEUDO64_STAGE4_MAPPING.md) preserves historical proposals. |
| 5 | Complete by disposition: existing Vulkan numerical evidence, compilation and visual spot checks are deemed sufficient within their recorded scope and limitations. D3D12 visual verification was not performed and is not a remaining Stage 5 gate; D3D12 numerical verification is out of scope. |
| 6 | Open: determine whether native FP64 improves runtime or compile-time performance over production FP32X, using production use cases only. |

Stage 5 acceptance is not proof of every input, device or backend. Compilation
does not establish numerical equivalence or visual correctness. The separate
Step 3 semantic audit of production, generated and packaged shaders remains
open; it and the unperformed D3D12 visual check are outside Stage 6 and do not
reopen the completed stages.

## Completed-stage evidence boundaries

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

## Stage 6: performance comparison

The only question in this stage is whether native FP64 can provide a
performance benefit over the production FP32X implementation:

- Evaluate runtime performance in actual production shader/preset use cases;
  do not treat synthetic or test-only probes as evidence of a production
  benefit.
- Evaluate shader compile-time performance using actual production shaders
  and the relevant production compiler paths.
- Compare matched implementations and report the measured conditions,
  methodology, variability and limitations. Keep runtime and compile-time
  findings distinct.
- Do not expand this stage into another numerical/visual acceptance study,
  general FP64 feasibility survey, configuration-option proposal or production
  migration. Any such follow-up requires a separate decision.
