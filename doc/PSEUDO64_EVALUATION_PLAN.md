# Pseudo-FP64 Evaluation Plan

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

Avoid or gate subnormal arithmetic where practical without changing valid
semantics; do not assume every GPU, compiler, or texture path flushes or
preserves subnormals. In particular, test texture-backed phase consumers at
zero, one, subnormal/normal transitions, and near cancellation against the
one-degree circular bound, and compare deliberate subnormal-to-zero cases.
Exercise discrete phase gates as well as modulation, demodulation, and trace
consumers. For width and raster, test threshold behavior and exact discrete
boundaries independently: tiny numerical differences cannot be excused by the
phase tolerance. Preserve invalid-input and zero-fallback behavior explicitly.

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
For a packaged shader without an associated preset, explicitly define and
justify its domain instead; for example, Famicom uses SFC timing modes.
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
   values, including binary64 and binary32 intermediate rounding, invalid
   inputs, and representational limits. Feed its output directly into the
   boundary prototype; externally supplied FP64-packed inputs are not enough.
3. **Complete raster geometry and timing sends.** Cover alternating clocks,
   exceptions, both field parities, interlace, source heights, sample positions,
   descriptor and texture transport, and legacy-to-send migration. Use actual
   shader procedures and resources; distinguish physical-clock references from
   the existing rounded implementation.
4. **Other consumers.** Inventory remaining reachable FP64 operations and
   their ranges. Cover division, rounding, comparisons, sampling and
   precomputation with independent oracles and adversarial boundary cases.
   Decide per operation whether float expansions, integer limbs, or another
   bounded representation provides acceptable behavior.
5. **Compatibility and numerical assumptions.** For each candidate, verify
   SPIR-V has no FP64, then compile a single-shader RetroArch probe on nightly
   and stable Vulkan and Windows D3D12 as relevant. Inspect logs for the
   intended compiler path. Compilation is not D3D execution: track contraction,
   reassociation, subnormal handling and rounding assumptions explicitly, and
   do not infer D3D numerical equivalence from a Vulkan result.
6. **Performance and decision.** Generalize performance from bounded operation
   counts, execution frequency, representative isolated probes, and their
   observed limitations. FP64-dependent code is not currently a performance
   bottleneck; measurements of real production passes are not required.

## FP64 mitigation priority

Prefer lower numerical priority values when their behavior meets the
documented operation contract. A proposed priority is the lowest demonstrated
viable choice among the methods evaluated, not necessarily a proven minimum.

| Priority | Technique | Preferred use |
| --- | --- | --- |
| 0 | Direct FP32 demotion | Where rounding and precision loss are demonstrably harmless |
| 1 | Algebraic simplification | Eliminate FP64 operations while preserving required intermediate rounding |
| 2 | Range reduction and normalization | Phase, periodic quantities and bounded offsets |
| 3 | Split representation / precomputation | High-low components, exact profile constants and shared values |
| 4 | Compensated FP32 arithmetic | Two-float or three-float expansions for continuous results |
| 5 | Bounded integer arithmetic | Exact counters, ratios, products, comparisons and modular operations |
| 6 | Bounded integer-limb emulation | Exact binary64 rounding, division and discrete boundaries |
| 7 | General software FP64 | Last resort when specialized bounded methods cannot cover the operation |

The priority describes mitigation risk and target complexity, not a mandate to
rewrite production code. Direct demotion is not acceptable when it changes
discrete indices, gate decisions, exact width transport or rounding-sensitive
boundaries. Bounded integer limbs are a fallback where simpler methods have
not been shown sufficient, not a requirement for every operation.

### Bounded priority investigation

The following finite families bound representative priority investigation.
For each operation, define the finite set of representative concrete methods,
selecting at least one per applicable family, and record each method's domain
and disposition. Identify a structural reason when a family is inapplicable.
Testing one method does not rule out other methods in that family or tier;
optional further optimization is separate work.

| Priority | Representative families |
| --- | --- |
| 0 | Direct FP32 demotion preserving the original operation order |
| 1 | Exact cancellation; power-of-two scaling or another applicable identity |
| 2 | Periodic reduction; bounded normalization or offset reduction |
| 3 | Precomputed constants; split high/low representation |
| 4 | Error-compensated sum; error-compensated product or quotient |
| 5 | Bounded integer or fixed-point arithmetic; bounded modular arithmetic |
| 6 | Fixed-size integer-limb arithmetic with explicit binary64 rounding |
| 7 | General software binary64 arithmetic |

Prefer inexpensive analytical screening before additional prototypes.
Classify each selected method or explicitly bounded family as:

- **Rejected empirically:** identify the tested method, applicable domain and
  reproducible counterexample.
- **Excluded analytically:** give the assumptions, domain and mathematical
  argument, such as information loss or an insufficient precision bound.
- **Inapplicable:** explain why the specific defining mechanism cannot address
  the operation; do not extend that conclusion to unrelated methods.
- **Not certified:** evaluation has not established that the method satisfies
  its contract, but neither a rejection nor an exclusion has been established.
- **Deferred:** the selected investigation has not yet been carried out.

Also record a viable candidate and its evidence and domain separately from
these dispositions. Failure to establish correctness is not proof of
infeasibility. One counterexample or analytical argument rejects only the
identified method or bounded family, not automatically its entire priority
tier. An entry proposing priority 1 needs a disposition for its selected
priority-0 method, not priorities 2 and above. Record plausible alternatives
outside the selected finite set as residual uncertainty; do not require
exhaustive exploration of conceivable algorithms.

A provisional priority can be recorded when lower-priority representatives
are deferred or not certified, but **either status blocks Stage 4 completion**
until each selected representative is shown viable, rejected, excluded or
inapplicable on its stated domain. An unresolved proposed candidate or required
domain likewise remains a blocker. Dispositions and bounded mapping do not
certify a candidate for production: real-GPU numerical and other acceptance
criteria still apply. Do not describe an untested proposal as demonstrated or
a provisional priority as a proven minimum.

### Contract and representation

For each method distinguish:

- **Semantics:** required values, intermediate rounding, comparisons, invalid
  and fallback behavior, and supported domain.
- **Transport:** information that must survive storage, stage boundaries and
  forwarding to each consumer.
- **Computation:** the representation and precision required by that consumer.

Use the representation each contract requires: binary32, canonical components,
bounded integers, binary64 bits or another defined representation. Exact
binary64 bits are a fallback, not a universal interface requirement.
Different methods may use different internals behind stable contract
interfaces. A shared method may dispatch to domain-specific implementations
when their conditions and behavior are documented, each preserves the full
applicable contract, and an identified general fallback covers other supported
inputs. Do not expand a supported domain merely to make an algorithm universal
or substitute preset-specific shortcuts for a shared contract.

## Evaluation exit criteria

The evaluation ends with a feasibility decision and a migration plan, not an
automatic production rewrite. A positive recommendation requires all of the
following; otherwise the decision is conditional or negative and the plan
identifies each blocking operation, evidence gap, and the work needed to
resolve it. Do not relabel an untested operation as acceptable.

1. **Complete scope.** Inventory every reachable FP64 operation in the current
   shader and generated-profile paths, including legacy, timing transport,
   sampling, precomputation and discrete consumers. Identify callers, input
   bounds, representation, fallback/invalid behavior, and whether it is covered
   by a candidate, proven unnecessary, or still a blocker. Declarations and
   unused helpers are distinguished from reachable operations.
2. **Numerical acceptance.** For each proposed bounded candidate, independently
   derive expected results and exercise real FP64 procedures on Vulkan at
   normal, endpoint, invalid and adversarial rounding inputs. Within its stated
   supported domain, require zero differences in discrete indices, ranges,
   validity and fallback decisions, and exact width reconstruction where the
   transport promises it. For other non-phase binary32 operation results,
   require equal output bits on the same implementation, treating signed zeros
   as equal and comparing NaN classification rather than payload. Phase error
   must be at most one degree circularly; endpoints 0 and 1 are equivalent. A
   phase tolerance does not authorize a changed discrete gate. Resolve gate
   semantics explicitly before accepting such a path. Record maximum errors,
   case counts, seeds and counterexamples.
3. **Transport and domains.** Cover profile and legacy inputs, supported scans
   and fields, RGBA32F send/read, and each required consumer; document exact
   bounds, unsupported inputs, subnormal policy, and zero/fallback semantics.
   Malformed descriptors and transport are out of scope; tests may assume valid
   generated descriptors. A positive Stage 4 recommendation must address
   the preset-derived domains and explicitly defined domains for packaged
   shaders without presets; identify unassessed production behavior outside
   that evaluation scope. A sampled pass is not a universal proof.
4. **Compatibility.** Verify every proposed candidate's transitive SPIR-V is
   FP64-free and run focused single-shader probes on stable and nightly
   Vulkan and Windows D3D12 as relevant, recording compiler paths. Record
   contraction, rounding and subnormal assumptions on the evaluation reference
   GPU, NVIDIA RTX 4060 Ti. Numerical behavior on other GPUs is out of scope.
   D3D compilation is not numerical execution.
5. **Performance generalization.** State per-invocation bounded work and
   whether it runs per frame, line, sample, fragment or tap. Use representative
   isolated comparisons where useful, and explain plausible scaling and known
   worst-case loop bounds. Do not infer real-pass timing from those probes or
   require production-pass measurements to complete this evaluation.
6. **Decision and handoff.** Publish the decision, evidence, limitations,
   unacceptable cases, open design choices, and an ordered migration plan with
   verification gates. The plan must not promise a complete migration where
   any required candidate or compatibility evidence remains missing.

Stage 4 completion additionally requires that no selected priority
representative remains **not certified** or **deferred**. This is separate
from the occurrence-count metric and the numerical acceptance gates.

## Stage 2: double-free width production

Prototype and test working/output widths and three-component width transport
against the real FP64 production sequence. The candidate must use profile
data and sample-rate inputs on the GPU; host-provided result widths or packed
widths are not valid case inputs. Real Vulkan execution is required.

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

The [stage 4 report](PSEUDO64_STAGE4_REPORT.md) tracks outstanding decisions,
coverage and blockers; detailed evidence remains in its linked subreports.
Stage 4 is **in progress**. Investigations must identify the outstanding map
decision or acceptance criterion they address. Preserve separate operation
rounding and discrete decisions, and do not infer full production-pass
coverage from sampled or synthetic inputs. Resolve discrete gate semantics
before accepting any phase approximation at a gate. The compatibility exit
criterion still applies to candidates being accepted.

Prioritize unresolved operation-map entries ahead of other Stage 4 work and
track their remaining count in the Stage 4 report. Resolve them as soon as
practicable through analytical screening or focused evidence. Do not relabel
an entry merely to lower the count; provisional priorities, deferred methods
and acceptance obligations must retain their actual status.
Resolve each entry for its applicable preset-derived domain, or the explicitly
defined domain of a packaged shader without an associated preset; exhaustive
enumeration of all possible inputs and outputs is not required.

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
from priority resolution and acceptance. Mapping completion requires every
occurrence to meet the rule above; it does not require production migration,
exhaustive optimization or final numerical, compiler and performance
acceptance. Real Vulkan reference and candidate execution remains mandatory
for numerical acceptance, not a prerequisite for recording an untested
fallback as a mapping proposal. Untested feasibility and acceptance
obligations must remain visible and cannot support a positive decision.
Likewise, provisional mappings with deferred or not-certified priority
representatives do not make those representatives nonblocking for Stage 4.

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
  [Vulkan test plan](VULKAN_SHADER_TEST_PLAN.md#coverage-priorities). Expand
  the Vulkan runner and shader extraction only as needed for real procedures;
  do not represent compute-only or buffer-only results as texture or fragment
  coverage.
