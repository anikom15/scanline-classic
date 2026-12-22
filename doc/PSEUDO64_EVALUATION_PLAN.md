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

The [compatibility investigation](RETROARCH_NIGHTLY_COMPATIBILITY.md) records
the current evidence: a bounded uniform raster-boundary prototype and an
integer-limb modular multiplication prototype agree with their respective
references in sampled Vulkan cases. Both have isolated compilation probes;
neither covers a complete production workflow. Vulkan is the behavioral
reference for this phase, while RetroArch compilation tests cover D3D.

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
   generated descriptors. A positive recommendation must cover all
   currently supported inputs or explicitly identify a separately approved
   scope restriction; a sampled pass is not a universal proof.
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

## Stage 2 implementation: double-free width production

### Goal and scope

Produce the working and output line widths as three binary32 components from
profile data and sample-rate inputs on the GPU, without FP64. Feed the
components directly into the existing uniform raster-boundary prototype.
This is a test-only feasibility implementation, not a production migration.
The one-degree phase tolerance from stage 1 does **not** apply to width or
discrete sample boundaries.

Cover every generated timing mode, including fixed and carrier-relative pixel
clocks, zero-subcarrier fixed clocks, legacy mode 0, and invalid mode IDs.
Support the current working and output sample-rate selection paths. The
separate generic `contract_frame_width_at_sample_rate` helper has different
clamping rules: inventory its uses, but do not assume this prototype covers it.
Full alternating/exceptional rasters, positions, texture transport, and
end-to-end timing sends remain stage 3 work.

Start with [`contract.inc`](../shaders/include/contract.inc),
[`generate_timing_profiles.py`](../scripts/generate_timing_profiles.py),
[`frame-width-transport.inc`](../shaders/include/frame-width-transport.inc),
and [`pseudo64-raster.inc`](../tests/experiments/shadercases/integration/pseudo64-raster.inc).
The existing [raster experiment](../tests/experiments/harness/pseudo64_raster_experiment.py)
is a reference for oracles and GPU dispatch, but currently receives width
components from the FP64 packing shader.

### Establish the production sequence

Before implementing arithmetic, run and document the actual Vulkan FP64 path:

1. `timing_profile_clocks_per_line` returns the nominal width as binary32;
   `timing_profile_pixel_clock_exact_hz` returns a generated binary64 clock.
   The latter is a rounded binary64 literal derived from the profile's fixed
   clock or exact carrier-relative ratio, not necessarily the exact physical
   rational. Mode 0 has explicit fallback values.
2. `contract_working_frame_width` checks `clock > 0`. If the working rate in
   MHz is positive, it computes `max(1, width * rate / clock)` in binary64,
   but `rate` is first formed by the **binary32** multiplication
   `dsp_working_fs * 1.0e6` and then promoted. Otherwise it returns the
   nominal width. Capture the binary64 multiplication and division in their
   actual order, not a single ideal rational operation.
3. `contract_output_frame_width` uses the output rate if positive, otherwise
   the working rate, and falls back to nominal width if the selected rate is
   not positive. It uses the same width arithmetic. Test selection separately.
4. `frame_width_pack` rounds the binary64 width to a high float, then packs
   the residual into middle and low floats; `frame_width_unpack` sums them in
   binary64. The documented bit-preserving width range is `[1, 2^31]`.
   Measure actual invalid and outside-range results rather than assuming
   that a failed comparison, NaN, infinity, or fallback has a particular
   behavior across compilers.

Use the real generated timing include and production functions in a reference
compute wrapper. Capture mode, rate input bits, generated clock bits,
binary64 width bits, all three component bits, validity/classification, and
the reconstructed value. Preserve signed-zero and nonfinite classifications
as diagnostics; do not silently clamp or manufacture successful outputs.

### Implement the candidate

1. Extend the test-only JSON-derived GPU profile lookup with the nominal
   binary32 line width and a double-free encoding of the **production-rounded
   binary64** pixel-clock constant. Fixed clocks and fractional
   carrier-relative clocks must use the same generated value as the production
   literal. Static generated clock bits or bounded integer limbs are acceptable;
   the host must not supply a precomputed result width or packed width per case.
   Validate the catalog with the production generator, generate only under
   `var/`, and check independently against the JSON-derived physical clock.
2. Reproduce working/output rate selection and the binary32 MHz-to-Hz
   operation before forming the width. Implement the required multiply,
   divide, binary64 rounding and three-float decomposition using bounded
   integer limbs or a demonstrably sufficient float expansion. Start with the
   existing limb and compensated-arithmetic helpers where applicable. Record
   operand bounds, intermediate widths, guard/sticky bits and rounding ties;
   handle overflow explicitly. Do not rely on `umulExtended` or on a fused
   `fma` residual in the RSLC HLSL path.
3. Produce the candidate components entirely in the GPU procedure. Poison any
   unused host width/clock operand slots, check candidate SPIR-V and transitive
   callees for FP64, and make unsupported inputs explicit. Do not introduce a
   successful-looking approximation for out-of-domain or invalid inputs.

### Paired tests and oracles

- Build independent rational references from the timing JSON. Maintain both
  the exact physical clock/width and an IEEE-rounded model of the generated
  binary64 clock, binary32 rate conversion, binary64 operations and final
  packing. Compare each separately with the actual FP64 GPU reference; a
  physical/FP64 discrepancy is not automatically a candidate defect.
- Cover all modes and legacy fallback; fixed and relative clocks; working and
  output rate-selection combinations; nominal 13.5, 16, 32 and 54 MHz rates;
  and deterministic fractional binary32 MHz inputs and their neighbors.
  Exercise zero, negative, positive subnormal, NaN, infinities, conversion
  overflow, invalid modes, and values around the `max(1, ...)` threshold.
  Verify actual GPU classifications and fallback behavior rather than
  generalizing from mathematical formulas.
- Include width and rounding boundaries around 1, binary32 exponent transitions,
  binary64 and binary32 halfway ties, the documented `2^31` transport limit,
  and values immediately outside it. Generate seeded cases and targeted
  cancellation/rounding cases; report unsupported or nonrepresentable cases
  separately rather than dropping them. Use the existing SFC PAL lines 234
  and 237 and their neighboring cases as mandatory regression examples.
- Compare component bits as diagnostics and compare their exact reconstructed
  sum with the production binary64 result within the documented transport
  range. Distinguish equivalent signed-zero components from unequal values.
  Record mismatches, maximum absolute and ULP errors, input and output bits,
  mode, rate, seed, device, and a reproducible first and worst case.

### Direct raster integration and acceptance

- In one candidate GPU path, pass the newly produced three components directly
  to `experiment_raster_start`; do not round-trip the produced width through
  the host or call FP64 packing in the candidate. Compare line starts and
  adjacent end boundaries with the real FP64 contract, pack/unpack, and
  uniform `raster_line_range`, as well as a rational oracle. Verify contiguous
  ranges and include both exact-integer boundaries and their neighbors.
- The current uniform prototype's binary64-rounding correction was tested
  only for boundaries below `2^24`. Enforce and report that limit for this
  integration; investigate and extend it separately before claiming larger
  boundary coverage. Alternating and exceptional-line paths are not covered
  by treating them as uniform.
- For the sampled in-scope valid cases, the target is **zero** unequal
  reconstructed widths within `[1, 2^31]`, zero mismatched discrete starts and
  ends within the tested raster limit, and matching reference classifications
  and fallback decisions. Report any failure and its magnitude; do not call a
  result migration-ready or substitute the phase tolerance for these targets.
  An intentional difference from production needs a separate design decision.
- Add focused unit and integration regressions for newly discovered failures,
  and retain broad deterministic measurements in the experiment. Keep normal
  discovery GPU-opt-in and fail explicitly if a requested Vulkan run lacks
  the SDK, GPU, required capabilities, or a reference result.

### Compatibility, performance, and feedback

Stage a single-pass RetroArch probe under `var/` and use dry runs to validate
stable/nightly Vulkan and Windows D3D12 selection. Live compilation is
authorized; choose focused cases, run one release/driver at a time, and
inspect the actual compiler path. Vulkan execution and compilation alone do
not establish D3D numerical equivalence.

Measure timestamped representative and adversarial producer-plus-raster GPU
dispatches against FP64, with device, workload, warmups, samples and loop bounds
recorded. Isolated timings are not real-pass costs or worst-case guarantees.
Update this plan and the compatibility report with exact case counts, errors,
counterexamples, limits, compilation status, performance, and unanswered
questions. Move completed stage 2 findings to a separate reference report when
appropriate; do not treat a sampled pass as proof of general equivalence.

Stage 2 findings and remaining questions are recorded in the
[stage 2 report](PSEUDO64_STAGE2_REPORT.md).

## Stage 3 implementation: raster geometry and timing sends

Start with actual generated profile descriptors, working widths, line ranges,
and positions on Vulkan. Derive line-clock starts independently from the JSON,
including alternating odd/even widths and scan/field-specific exceptions.
Cover both field orders and both supported scans, and do not invent PC Engine
interlace data. Compare the production sequence's separately rounded binary64
multiplication and division against an independently rounded oracle and the
exact physical clock. Include the exception and neighboring lines, first and
last field boundaries, integer sample positions around each boundary, and
invalid descriptors. Keep uniform mode 0 distinct.

Develop a test-only double-free nonuniform candidate that consumes the
stage 2 width components directly on the GPU. Its arithmetic must reproduce
the FP64 operation order and discrete rounding; do not simply divide a
rounded float width or assume the uniform boundary algorithm handles profile
clocks. Verify its intermediate bounds, guard/sticky rounding, and any
unsupported domain explicitly. Compare starts, ends, contiguous ranges and
positions with production and rational references; report unequal boundaries
or positions without a tolerance. Keep the existing below-`2^24` boundary
limit until a separately validated extension exists.

Then exercise actual RGBA32F timing-send write/read behavior, including
version/header validation, width components, phase endpoints, subnormal
phase and producer/consumer consistency. Compare legacy and send consumers
for matching inputs and test the 1 kHz signal floor without discarding
fractional-Hz precision above it. Texture-backed and fragment-stage tests must
use real Vulkan resources, not buffer-only stand-ins. Expand the harness if
needed. Follow up with narrowly selected RetroArch compilation probes and
measurements, and document missing paths rather than treating an isolated
compute result as full stage 3 coverage.

Stage 3 findings and remaining questions are recorded in the
[stage 3 report](PSEUDO64_STAGE3_REPORT.md).

## Stage 4 implementation: other consumers

The [stage 4 report](PSEUDO64_STAGE4_REPORT.md) inventories the remaining
operation families and records the first consumer and precomputation probes.
Stage 4 is **in progress**: bounded uniform-field length, physical deskew and
clamp-window candidates exist. Deskew includes selected texture-backed and
below-one cases; behavior outside its stated domain is out of scope.
The clamp candidate does not cover the complete clamp procedure. A bounded
first-line RGB nearest-selection sample exists, but does not cover deskew,
FIR taps or filtered output. Profile presentation fitting, Famicom gates,
field-rate calculation and several transport consumers still lack accepted
double-free paths. In particular, do not simplify a 2:1 display sample ratio
without reproducing the current separately rounded operations and discrete
sample decisions.

Continue by implementing and testing these paths against production procedures
and independent rounded oracles, extending texture-backed sampling and
comparison-edge coverage. Distinguish finite bounded candidates from invalid
modes, zero and unsupported rates; malformed descriptors and transport are
excluded. Record where source inputs or real configurations limit a proposed
bound; do not extend results from synthetic offsets to a complete production
pass. Resolve the discrete
gate semantics before accepting any phase approximation at a gate. Stage 5
must still compile every proposed candidate on the required RetroArch targets.
Malformed descriptors and other GPUs are excluded from this evaluation;
candidate results are for valid generated descriptors on the reference GPU.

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
- Preserve the coverage ordering in the
  [Vulkan test plan](VULKAN_SHADER_TEST_PLAN.md#coverage-priorities). Expand
  the Vulkan runner and shader extraction only as needed for real procedures;
  do not represent compute-only or buffer-only results as texture or fragment
  coverage.
