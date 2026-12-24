# Pseudo-FP64: Evaluation Acceptance

Part of the [evaluation plan](PSEUDO64_EVALUATION_PLAN.md).

## Evaluation exit criteria

Stage 4 is **frozen as a conditional handoff** as of 2026-12-23, with its
remaining mapping, priority and acceptance obligations planned for
post-migration follow-up.
Work on a gap may be pulled into migration when it prevents a
behavior-preserving replacement. Subsequent documentation updates record
actual implementation changes and certification, not a new Stage 4 evaluation.
The [Pseudo64 API implementation plan](PSEUDO64_API_IMPLEMENTATION_PLAN.md)
is being implemented; see its migration progress and remaining metrics for the
current status. Stages 5 and 6 remain post-migration work. This sequencing does
not certify a candidate or imply full evaluation acceptance.

A positive full-evaluation recommendation still requires the following
criteria. Until then, retain the conditional decision, identify the affected
operations and evidence gaps, and do not relabel untested work as acceptable.

1. **Complete scope.** Inventory every reachable FP64 operation in the current
   shader and generated-profile paths, including legacy, timing transport,
   sampling, precomputation and discrete consumers. Identify callers, input
   bounds, representation, valid fallback behavior, and whether it is covered
   by a candidate, proven unnecessary, or still unresolved. Declarations and
   unused helpers are distinguished from reachable operations.
2. **Numerical acceptance.** Except for the Famicom contract below, for each
   proposed bounded candidate independently derive expected results and
   exercise real FP64 procedures on Vulkan at normal, endpoint and adversarial
   rounding inputs in scope. Within its stated
   supported domain, require zero differences in discrete indices, ranges,
   validity and fallback decisions, and exact width reconstruction where the
   transport promises it. For other non-phase binary32 operation results,
   require equal output bits on the same implementation, treating signed zeros
   as equal and comparing NaN classification rather than payload. Phase error
   must be at most one degree circularly; endpoints 0 and 1 are equivalent. A
   phase tolerance does not authorize a changed discrete gate. Resolve gate
   semantics explicitly before accepting such a path. Record maximum errors,
   case counts, seeds and counterexamples.
   The SD bandlimit and VGA display filtering fractions are exceptions: for
   their shipped unequal-width domains, an absolute error of at most `2^-24`
   input samples is permitted. For H-sync deskew, comparing the same display
   sampler with the candidate and binary64-reference deskew offsets, an
   additional fraction error of at most `2^-20` input samples is permitted.
   For these sampling exceptions, tap origins, nearest selections, field
   bounds, bypass sampling and validity remain exact. Rendered filter output
   still requires separate acceptance.

   Clamp porch averaging has a separate safety-based exception: its window
   endpoints and chosen samples need not match the binary64 reference exactly,
   provided the samples remain in the appropriate non-sync blanking region,
   outside active video and border. Preserve nonempty valid windows, field and
   texture bounds, bypass behavior and diagnostic handling. The normal-line
   and vertical-sync regions differ because the generated sync pulse reverses
   there; see the [clamp disposition](PSEUDO64_STAGE4_STORAGE_CLAMP.md#frozen-clamp-disposition).
   The observed one-sample boundary difference is evidence, not an approved
   universal error bound. AGC is outside this clamp disposition. None of
   these exceptions relaxes requirements for unrelated operations.

   For `famicom-special`, the integer-degree candidate is accepted against
   exact rational phase and discrete waveform decisions for SFC modes 1-4
   and supported UI steps. Legacy FP64 bits or gate decisions are not its
   acceptance target. Production integration, rendering and compatibility
   are still open; see the [evidence](PSEUDO64_STAGE4_FIELD_PHASE.md#accepted-integer-famicom-gate).
3. **Transport and domains.** Cover profile and legacy inputs, supported scans
   and fields, RGBA32F send/read, and each required consumer; document exact
   bounds, unsupported inputs, subnormal policy, and zero/fallback semantics.
   Timing profile 0 is outside scope. Cover actual preset values and supported
   UI parameter ranges and steps; manually specified values finer than a UI
   step may have undefined behavior. This is an evaluation boundary, not a
   requirement to quantize parameters at runtime.
   Invalid inputs, malformed descriptors and transport, and hypothetical inputs
   outside concrete application domains are out of scope; tests may assume
   valid generated descriptors. A positive full-evaluation recommendation must address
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
   post-migration verification milestones. Do not claim a validated migration
   where required candidate or compatibility evidence remains missing.

Unresolved representatives and acceptance gaps are not Stage 4 handoff
blockers; they remain open post-migration obligations. Their counts are
separate from occurrence coverage and from numerical acceptance.

