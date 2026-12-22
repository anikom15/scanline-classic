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
6. **Performance and decision.** Measure representative GPU workloads and
   worst-case loop costs against the FP64 reference, including impact on real
   passes. Report observed errors, coverage gaps, compilation and execution
   environments, costs, and unacceptable cases. Only propose production
   migration once the complete relevant paths, numerical behavior and
   performance have defensible evidence.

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
and [`pseudo64-raster.inc`](../tests/shadercases/integration/pseudo64-raster.inc).
The existing [raster experiment](../tests/harness/pseudo64_raster_experiment.py)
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

### Stage 2 implementation feedback

The test-only [width procedure](../tests/shadercases/integration/pseudo64-profile-width.inc)
now derives working and output widths from a JSON-derived GPU catalog and
passes the resulting components directly to the uniform raster candidate.
The [experiment](../tests/harness/pseudo64_width_experiment.py) compares it
with the actual generated profile, FP64 contract, transport pack/unpack, and
uniform raster procedures. Its independent model uses the physical JSON clock,
the separately rounded production clock, and the binary32 rate conversion.
Generated catalog and staged probe files are kept under `var/`. Candidate
SPIR-V contains no FP64 types or capability; per-case clock and width output
slots are initially poisoned.

The positive finite arithmetic multiplies two at-most-24-bit binary32
significands into at most 48 bits. It normalizes the product against the
53-bit binary64 clock significand and uses 52 quotient iterations with a
guard/sticky decision and ties-to-even rounding. The shifted remainder is less
than twice the 53-bit denominator, so it fits in two 32-bit limbs. The
normalization shift is bounded by 53 iterations, and the multiplication by 24;
there is no `umulExtended` or fused `fma` dependency. For these bounded operands,
an exact binary64 division halfway tie cannot occur: normalization adds at
least five zero bits to the at-most-48-bit numerator, and the 53 quotient
positions require another 52; a 53-bit denominator cannot provide the extra
factor of two needed for a half-integer quotient. The rounding branch remains
implemented. Packing has separate binary32 halfway tests in both tie
directions and around exponent transitions.

On the NVIDIA RTX 4060 Ti, Vulkan API 1.4.357, **5,914 sampled cases**
cover all 24 mode IDs including legacy, rate selection, invalid IDs, rate
overflow, nonfinite values, exponent and transport boundaries, two
MHz-to-Hz halfway ties and their neighbors, seeded inputs (seed 12479), and
SFC PAL lines 234 and 237 and neighbors. The GPU reference returned 5,792
finite widths, 120 infinities, and two NaNs. Candidate and reference had zero
width/classification or clock mismatches, and their component values agreed
ignoring equivalent signed zeros. All 5,757 sampled widths in `[1, 2^31]`
reconstructed exactly; all 5,624 eligible uniform raster start/end pairs
below `2^24` agreed, with no eligible pairs omitted. The rational
binary64-product oracle also agreed for those raster pairs.

There are **72 model/reference differences**, all involving positive
subnormal rate inputs. For example, legacy mode with working-rate bits
`0x00000001` returns nominal width `858` on both GPU paths, while the
gradual-underflow model selects that positive rate and clamps the width to
`1`. This is consistent with the GPU comparison treating the input as zero,
not evidence of portable subnormal behavior. The exact physical widths differ
from the rounded GPU widths in 5,170 samples; all 72 physical boundary
differences and all 72 differences after rounding physical width to binary64
are in these subnormal-model cases. No other physical boundary differences
were observed. These observations are samples, not a proof or a policy for
other drivers.

#### Additional arithmetic and subnormal investigation

The `--arithmetic-study` option adds two independent unit-level checks on the
same GPU; unlike the profile integration test, their operands are supplied
directly by the host. A synthetic FP64 shader evaluates the same
multiply/divide/max expression, and a rational oracle independently rounds
the exact quotient. Of 16,849 cases, including 16,384 seeded cases (seed
42027) and 465 clock values constructed near binary64 quotient halfways
across exponents 0 through 30, there were no candidate/FP64 or FP64/oracle
differences; the maximum candidate error was zero ULP.

The same study checks 20,107 binary64 widths against the actual FP64 packer,
and independently derives each component from exact rational residuals. These
include high-component halfway ties, positive and negative residual rounding
ties, exponent transitions, 16,384 seeded widths (seed 42028), and the
`2^31` boundary and neighbors. There were no component differences, including
zero signs. All 20,106 in-range values reconstructed exactly in both the
candidate and the production GPU unpacker. The single outside-range sample is
reported separately and is not evidence that the transport guarantees values
outside its documented range.

The `--subnormal-study` option tests 138 positive and negative zero,
subnormal, and adjacent normal inputs. In a separate comparison/multiplication
wrapper, all 66 sampled positive subnormals compared as zero, while both
sampled positive normals compared as positive. Conversion to Hz differed from
the gradual-underflow model for 132 inputs: the sampled nonzero subnormals of
both signs. In 1,656 working/output selection cases over three modes, the
candidate and actual FP64 contract matched in every case; 594 differed from
the gradual-underflow oracle, all with a positive subnormal selected by that
oracle. This narrows the observed behavior on this GPU but does not establish
portable treatment of subnormals or mandate that other implementations
flush them. The regression accepts either behavior only when the candidate
matches the actual contract.

Eight focused Vulkan tests cover profile/rate selection, invalid and nonfinite
inputs, rate-conversion and division boundaries, packing ties and transport
endpoints, subnormal selection, and the SFC PAL boundaries and contiguous
lines. They are opt-in. The
`contract_frame_width_at_sample_rate` helper has no callers in the current
`shaders/` tree; its different semantics have not been implemented here.

With 1,024 invocations, two warmups and five measured runs, isolated
producer-plus-raster dispatch median timings were 14,496 ns FP64 versus
14,560 ns limbs for representative inputs, and 14,976 ns versus 14,432 ns
for the boundary-input workload. Ranges overlapped substantially; these
small dispatch measurements neither establish equivalent performance nor
measure real-pass or worst-case costs. After live testing was authorized,
the isolated generated-profile width probe passed individually on stable and
nightly Vulkan and Windows D3D12. Nightly D3D12 reported RSLC with its HLSL
and tables directly; nightly Vulkan reported RSLC. These are compilation
smoke tests, not D3D numerical execution or real-pass validation.

Remaining stage 2 follow-up: characterize
subnormal input behavior on other implementations or decide its supported
domain; expand adversarial/exhaustive arithmetic and transport coverage; and
measure real passes and worst cases. The sampled result supports further
investigation but does not establish migration readiness. Stage 3 must still
cover nonuniform raster geometry, texture transport, and timing sends.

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

### Stage 3 feedback: bounded profile geometry

On an NVIDIA GeForce RTX 4060 Ti, the FP64 production procedures and the
test-only double-free candidate matched JSON-derived descriptors, widths,
clock starts, line boundaries and sample positions in 16,422 Vulkan cases.
The GPU candidate obtains its width directly from the stage 2 producer.
Cases cover both field-order inputs and frame parities, supported progressive
and interlaced scans, alternating clocks and exception-adjacent lines, and
0.001, 0.0010005, 13.5, 13.500001, 32 and 54 MHz rates, and legacy mode
0 at zero and the same rates. The sampled FP64 boundaries also matched
the exact physical reference. PC Engine interlace is intentionally omitted:
neither mode defines it.

An independent synthetic study exercised 4,229 nonuniform boundaries,
including neighbors of exact integer boundaries and 4,096 seeded inputs
(seed 11383). The candidate matched the production operation order and the
separately rounded binary64 oracle; 166 out-of-range results were explicitly
rejected. No sample-boundary differences were observed. These results are
sampled evidence, not proof for every input or GPU.

The candidate uses integer limbs to reproduce binary64 multiplication and
division rounding and then searches line boundaries for sample positions.
Its supported profile subset requires at most one exception per field,
integer clocks, widths from 1 through `2^31`, and field clock and sample
endpoints below `2^24`. It rejects invalid inputs, rates below 1 kHz other
than zero instead of silently approximating them. Uniform mode 0 has a
separate candidate search, tested against the legacy division path on 512
additional seeded cases. A synthetic alternating raster also tests empty
lines and duplicate sample boundaries.
Out-of-range profile data must fail generation rather than truncate.
This prototype does not change production behavior or define unsupported
input semantics for a future implementation.

The revised isolated geometry fragment probe compiled individually on nightly and
stable Vulkan and Windows D3D12. Nightly D3D12 used RSLC's HLSL and tables
directly; nightly Vulkan also reported RSLC. Logs are under `var/`:
`run-29f4_6sx`, `run-6dqdhd1g`, `run-4o5dc2qp` and `run-pnviswev`,
respectively. These are compilation tests only, not D3D numerical or visual
validation.

### Stage 3 feedback: texture and consumer evaluation

The [fragment harness](../tests/harness/vulkan-fragment.c) renders into an
11-by-1 RGBA32F image, transitions it for sampled access, then runs a second
fragment pass and copies its result to a host buffer. With Vulkan validation
enabled, tests execute the actual `send-timing.slang` fragment body with
test-provided vertex inputs, then production send readers and selected
modulation, simple demodulation, trace and Famicom gate code. The candidate
producer can replace only the width and phase results in that body. An
independent FP64-free fragment consumer reads the actual texture components,
descriptor and exception and feeds them into the candidate raster arithmetic.
Its SPIR-V has no FP64 capability or type. The test wrapper is not the complete
RetroArch pass, and Famicom gate code is exercised with a texture phase as a
future consumer, not claimed to be a current send consumer.

The texture tests cover legacy mode 0, selected SFC and PSX progressive and
interlaced fields, width-component reconstruction, invalid version and size,
and matching legacy/send descriptors and selected consumers. Candidate width
and phase are fed through the GPU image without host round trips. Separately,
7,818 valid widths, including exponent and halfway transitions and 4,096
seeded values, decoded the three independently packed components back to
the exact binary64 bits; the decoder assumes valid canonical packed components
in `[1, 2^31]`, not arbitrary malformed texels. A rounded-up high component
requires an extra bit while decoding near powers of two.

On this GPU, RGBA32F fetch preserved sampled `+0`, `-0`, both subnormal
extremes and the smallest normal phase as bits. Sampled subnormal phases
were then flushed by `carrier_phase` arithmetic; modulation and trace
agreed with zero to the tested tolerance. Endpoint phases 0 and 1 produced
equal sampled modulation, simple demodulation and gate results. These are
device-specific observations, not promises about other GPUs.

**Discrete phase risk:** a one-degree circular tolerance does not preserve
a gate decision. With sample index 0, NTSC offset and color phase 5,
texture phases `0x3f3fff73` and `0x3f3fff75` produce gate values 0 and 1,
despite differing by only two binary32 ULPs. At intermediate phase
`0x3f3fff74`, the tested GPU selected phase bin 6; separately rounded
binary32 evaluation of `12 * phase + 1e-4` selects bin 7, while a fused
evaluation selects bin 6. The current source permits contraction. Decide
the required gate semantics and cross-driver determinism before treating a
bounded phase approximation as interchangeable at discrete gates; do not hide
this difference under the phase tolerance.

The isolated timing-texture consumer probe compiled individually on nightly
and stable Vulkan and Windows D3D12 (`run-93ypbwka`, `run-rvp7rf1b`,
`run-tvc3apr9`, `run-fk4jm9z2`). Nightly D3D12 used RSLC's direct HLSL and
tables. These checks do not execute or numerically validate D3D.

For an isolated texture-backed fragment comparison of 2,816 fragments after
two warmups, five GPU timestamp samples on this GPU gave median FP64 versus
candidate times of 7.168 versus 53.248 microseconds for the SFC exceptional
line and 6.144 versus 52.224 microseconds for the PSX alternating line.
The benchmark checks every output against the JSON oracle; its constant-input
test pass is not a full production pass, and timestamp resolution is coarse.
The candidate was roughly 7-9 times slower in these samples. Measure actual
passes and optimize or redesign before choosing a production migration.

Stage 3's bounded prototype and sampled local evaluation are complete.
Carry forward the discrete-gate decision, canonical/malformed transport
validation, broader geometry and other GPUs, D3D numerical execution, and
full-pass performance to stages 4-6. Only one physical Vulkan GPU was
available locally. The present results do not authorize a production
migration or establish that all send consumers are covered.

## Method and boundaries

- Keep experiments and GPU adapters in `tests/`, with generated data and caches
  under `var/`. Execute production code in the reference, not a rewritten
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
