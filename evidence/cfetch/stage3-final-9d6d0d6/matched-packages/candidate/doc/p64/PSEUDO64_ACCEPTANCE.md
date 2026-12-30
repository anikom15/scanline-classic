# Pseudo-FP64: Evaluation Acceptance

Part of the [evaluation plan](PSEUDO64_EVALUATION_PLAN.md).

## Evaluation exit criteria

Stage 4 was frozen as a conditional handoff on 2026-12-23. Stages 1-5 are
complete by disposition. The existing Stage 5 evidence, including Vulkan
numerical evidence, compilation and visual spot checks, is accepted with its
recorded limitations; D3D12 visual verification was not performed and is not
a remaining Stage 5 gate. D3D12 numerical verification is outside the
evaluation scope. This is not universal equivalence or coverage of every
configuration.

The [FP32X handoff](FP32X_API_IMPLEMENTATION_PLAN.md) tracks the separate
open production/package semantic audit and Stage 6 performance comparison.
The audit is separate from Stage 6, whose only scope is runtime and compile-time
performance of native FP64 versus production FP32X in production use cases.
The following contracts and evidence boundaries remain authoritative.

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
   bounds, bypass sampling and validity remain exact. Existing sampled output
   and visual spot checks are accepted within their stated scope, not as proof
   of every rendered configuration.

   Clamp porch averaging has a separate safety-based exception: its window
   endpoints and chosen samples need not match the binary64 reference exactly,
   provided the samples remain in the appropriate non-sync blanking region,
   outside active video and border. Preserve nonempty valid windows, field and
   texture bounds, bypass behavior and diagnostic handling. The normal-line
   and vertical-sync regions differ because the generated sync pulse reverses
   there; see the [clamp disposition](PSEUDO64_STAGE4_STORAGE_CLAMP.md#frozen-clamp-disposition).
   The observed one-sample boundary difference is evidence, not an approved
   universal error bound. AGC is outside this clamp disposition. None of
   these exceptions relaxes requirements for unrelated operations. The user
   deemed the existing clamp evidence sufficient; untested cases remain
   documented limitations, not blockers to that decision.

   For `famicom-special`, the integer-degree candidate is accepted against
   exact rational phase and discrete waveform decisions for SFC modes 1-4
   and supported UI steps. Legacy FP64 bits or gate decisions are not its
   acceptance target. The candidate is integrated; see the
   [evidence](PSEUDO64_STAGE4_FIELD_PHASE.md#accepted-integer-famicom-gate).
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
4. **Compatibility.** Stage 5 is complete by disposition; the
   [compiler report](PSEUDO64_STAGE4_COMPILATION.md) records the relevant
   stable/nightly Vulkan and Windows D3D12 checks. Visual D3D12 verification
   was not performed. Numerical behavior on D3D12 and other GPUs is out of scope;
   Vulkan rounding, contraction and subnormal observations must not be
   presented as D3D12 numerical evidence. Compilation is not execution.
5. **Performance comparison.** Determine only whether native FP64 improves
   runtime or compile-time performance over production FP32X. Use production
   shader/preset use cases for both kinds of measurements; synthetic and
   test-only probes do not establish a production benefit. Report the
   conditions, methods, variability and limitations, keeping runtime and
   compile-time results distinct.
6. **Decision and handoff.** Record the performance conclusion and its
   evidence and limitations. Production adoption, configuration options and
   another migration plan are outside this stage.

Historical `Not certified` and `Deferred` labels describe the evidence at
the time of the Stage 4 handoff, not the current Stage 5 disposition.

