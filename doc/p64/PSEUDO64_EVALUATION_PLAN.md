# Pseudo-FP64 Evaluation Plan

This document preserves the evaluation's historical questions and evidence
requirements. Stage 4 is frozen. The
[current implementation handoff](FP32X_API_IMPLEMENTATION_PLAN.md) prohibits
bounded and general FP64 emulation in production and records the accepted
integer Famicom phase/gate contract. Historical binary64-equivalence
proposals below do not override those decisions.

## Objective

Determine whether shader-side 32-bit arithmetic can replace the FP64 operations
that block RetroArch nightly D3D12 without unacceptable changes in behavior or
performance. This is an evaluation, not authorization to narrow production
calculations unrelated to phase or a claim that existing prototypes are complete.
Phase is a bounded, periodic quantity; stored non-normalized phase values are
a design problem, including in legacy paths, not intended behavior to preserve.
The minimum supported nonzero video-signal frequency is **1 kHz**; this is a
lower bound, not a quantization step. Retain the existing finer precision of
frequencies above that bound, including fractional-Hz profile values. Zero
remains meaningful where it selects a documented fallback or disables a carrier.
Treat other below-minimum values as unsupported explicitly rather than silently
clamping them to a successful-looking signal.

The precision of generated profile constants is distinct from user parameter
steps. Manually entered parameter values finer than the UI's declared step
have undefined behavior and are outside evaluation scope; no runtime
quantization is implied.

Avoid or gate subnormal arithmetic where practical without changing valid
semantics; do not assume every GPU, compiler, or texture path flushes or
preserves subnormals. In particular, test texture-backed phase consumers at
zero, one, subnormal/normal transitions, and near cancellation against the
one-degree circular bound, and compare deliberate subnormal-to-zero cases.
Exercise discrete phase gates as well as modulation, demodulation, and trace
consumers. For width and raster, test threshold behavior and exact discrete
boundaries independently: tiny numerical differences cannot be excused by the
phase tolerance. Preserve valid zero-fallback behavior explicitly.

Real GPU execution is explicitly required for this evaluation and for
numerical acceptance; completing the map does not waive it. CPU compilation,
source inspection and independent host oracles are preparatory evidence only.
Vulkan execution on the NVIDIA RTX 4060 Ti is the numerical reference.
RetroArch compilation probes establish only supported
shader/compiler paths and do not establish numerical equivalence or replace
live GPU execution. D3D12 numerical execution is outside the local reference
scope unless separately evaluated.

For Stage 4 unresolved entries, define the required domains from real
production presets and their reachable configurations, rather than all
conceivable shader inputs and outputs. Include supported parameter ranges
and runtime states represented by those presets, not just sampled defaults.
Debug parameters are unreachable for this evaluation. Timing profile and mode
parameters outside their intended use are also unreachable, even where they
must be exposed as parameters. Timing profile 0 is outside scope and is not
a reason to retain or replace an operation.
For a packaged shader without an associated preset, explicitly define and
justify its domain instead; for example, Famicom uses SFC timing modes.
Invalid or malformed inputs and hypothetical inputs outside concrete preset
or application domains are outside evaluation acceptance and do not block
migration. Existing negative-control tests may still exercise them. Valid
fallbacks and all reachable supported parameter ranges remain in scope.
This bounds the evaluation, not a license to silently change production
behavior outside it. A sampled pass is not proof for an entire domain.

Texture-backed and fragment-stage claims require actual Vulkan images or
samplers, stage transitions and sampled fetches as applicable. Compute-buffer
or host stand-ins may cover arithmetic but must not be presented as texture or
fragment coverage. Requested GPU tests must fail explicitly if the Vulkan SDK,
device, required capabilities or reference result is unavailable.

## Work and acceptance evidence

1. **Profile phase procedure.** The sampled Vulkan implementation and its
   remaining follow-up are recorded in the
   [stage 1 report](PSEUDO64_STAGE1_REPORT.md).
2. **Double-free width production.** Prototype profile clock and sample-rate
   arithmetic that produces the three-component width without an FP64 shader.
   Compare the actual production operation sequence and independent rational
   values, including binary64 and binary32 intermediate rounding and
   in-scope representational limits. Feed its output directly into the
   boundary prototype; externally supplied FP64-packed inputs are not enough.
3. **Complete raster geometry and timing sends.** Cover alternating clocks,
   exceptions, both field parities, interlace, source heights, sample positions,
   descriptor and texture transport, and legacy-to-send migration. Use actual
   shader procedures and resources; distinguish physical-clock references from
   the existing rounded implementation.
4. **Other consumers.** Inventory remaining reachable FP64 operations and
   their ranges. Cover division, rounding, comparisons, sampling and
   precomputation with independent oracles and adversarial boundary cases.
   The historical investigation considered float expansions, integer limbs
   and other bounded representations. Production now follows the frozen
   selected contracts without FP64 emulation.
5. **Compatibility and numerical assumptions (post-migration).** For each candidate, verify
   SPIR-V has no FP64, then compile a single-shader RetroArch probe on nightly
   and stable Vulkan and Windows D3D12 as relevant. Inspect logs for the
   intended compiler path. Compilation is not D3D execution: track contraction,
   reassociation, subnormal handling and rounding assumptions explicitly, and
   do not infer D3D numerical equivalence from a Vulkan result.
6. **Performance and decision (post-migration).** Generalize performance from bounded operation
   counts, execution frequency, representative isolated probes, and their
   observed limitations. FP64-dependent code is not currently a performance
   bottleneck; measurements of real production passes are not required.

## FP64 mitigation priority

See the [priority framework](PSEUDO64_PRIORITY_FRAMEWORK.md) for methods, dispositions and contract representations.

## Evaluation exit criteria

See [evaluation acceptance](PSEUDO64_ACCEPTANCE.md) for the conditional handoff and post-migration criteria.

## Stage 2: double-free width production

This historical evaluation prototyped working/output widths and
three-component transport against the former FP64 sequence using profile
data and sample-rate inputs on the GPU. Scalar rate-adjusted widths now
supersede that transport; see the [current contract](PSEUDO64_API_IMPLEMENTATION_PLAN.md#width-and-rate-contract).

Detailed implementation, arithmetic bounds, live GPU findings, failures and
remaining stage 2 work are recorded in
[PSEUDO64_STAGE2_REPORT.md](PSEUDO64_STAGE2_REPORT.md).

## Stage 3: raster geometry and timing sends

Cover profile-derived alternating/nonuniform raster geometry and actual
RGBA32F timing-send write/read behavior on real Vulkan resources. Compare
production procedures and independent oracles for starts, ends, positions,
transport, legacy/send consistency and supported fields and scans.

Detailed implementation, GPU findings, texture coverage and remaining stage 3
work are recorded in
[PSEUDO64_STAGE3_REPORT.md](PSEUDO64_STAGE3_REPORT.md).

## Stage 4 implementation: other consumers

The [stage 4 report](PSEUDO64_STAGE4_REPORT.md) records the conditional
handoff, remaining decisions and supporting evidence. Preserve the accepted
operation-specific rounding and discrete decisions, and do not infer full
production-pass coverage from sampled or synthetic inputs. Famicom follows
its accepted rational gate rather than legacy FP64 gate equivalence.

Retain the actual status of provisional priorities, deferred methods and
unassessed domains; do not relabel them merely to lower a count. Follow up
over the applicable preset-derived domain or explicitly defined packaged-shader
domain, not all hypothetical inputs. The immediate next step is implementing
the finalized [API implementation plan](PSEUDO64_API_IMPLEMENTATION_PLAN.md),
not additional Stage 4 investigations.

## Stage 4.5: code-change priority mapping

Stage 4.5 is a finite operation-level classification and feasibility
exercise. Cover production and generated shader occurrences, declarations,
packaged shaders and unused helpers, including their real callers. A
production occurrence is mapped when the map records:

- the operation or declaration, affected callers, and a concrete removal,
  interface change or replacement;
- supported-domain and numerical requirements, with unresolved assumptions
  explicitly identified;
- a technically viable implementation approach or fallback for the required
  domain, with supporting evidence and outstanding feasibility obligations;
- its priority and evidence, or explicit provisional or unresolved priority
  status and residual uncertainty.

A bounded prototype that covers only part of the required domain does not by
itself establish a fallback for the rest. An unresolved priority alone does
not make an otherwise complete mapping unmapped. Split entries when their
operations require different priorities, but do not introduce mode-specific
function separation for a genuinely shared operation.

The [priority map](PSEUDO64_STAGE4_MAPPING.md) tracks proposals and the
[stage 4 report](PSEUDO64_STAGE4_REPORT.md) tracks mapping coverage separately
from priority resolution and acceptance. Full mapping completion requires every
occurrence to meet the rule above; it does not require production migration,
exhaustive optimization or final numerical, compiler and performance
acceptance. Real Vulkan reference and candidate execution remains mandatory
for numerical acceptance, not a prerequisite for recording an untested
fallback as a mapping proposal. Untested feasibility and acceptance
obligations must remain visible and cannot support a positive full-evaluation
decision. Unfinished mapping and priority work is deferred past migration.

## Stages 5 and 6: post-migration

After migration, complete Stage 5 candidate compatibility and numerical
assumption checks, including the relevant stable/nightly compiler paths and
real-GPU evidence. Complete Stage 6 performance generalization and the final
feasibility decision then. Preserve the existing evidence and document any
remaining discrepancies; compilation alone is not numerical acceptance.

## Method and boundaries

- Keep evaluation-only tests and support in `tests/experiments/`, shared GPU
  adapters in `tests/harness/`, and generated data and caches under `var/`.
  Execute production code in the reference, not a rewritten
  approximation. Report missing capabilities and tool failures explicitly.
- Derive profile values independently from the JSON. Compare exact physical
  answers and the actual FP64 sequence separately; a difference between them
  is not automatically a production defect.
- Record ranges, seed, device, case counts, reproducible counterexamples and
  maximum errors. Include edge and transition cases as well as typical
  profiles. A sampled pass is not proof of equivalence.
- Keep RetroArch runs narrowly scoped: one shader or preset and one
  release/driver at a time; do not run the full compilation matrix by default.
- Run focused tests that cover the change or decision; do not run unrelated
  tests without a reason. Consolidate redundant tests, fixtures and test
  functions when their distinct behavioral, negative-control and GPU/resource
  coverage remains intact. Deprecate tests that no longer provide useful
  coverage only after preserving any evidence and regression protection still
  needed by the map or acceptance criteria.
- Preserve the coverage ordering in the
  [Vulkan test plan](../VULKAN_SHADER_TEST_PLAN.md#coverage-priorities). Expand
  the Vulkan runner and shader extraction only as needed for real procedures;
  do not represent compute-only or buffer-only results as texture or fragment
  coverage.
