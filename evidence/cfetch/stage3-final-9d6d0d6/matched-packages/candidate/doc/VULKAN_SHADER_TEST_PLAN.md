# Vulkan Shader Unit and Integration Test Plan

## Goal and scope

Execute the actual shader code on a real Vulkan GPU as a reference for shader
behavior and precision-preserving compatibility work. In particular, use
FP64 references to assess whether FP32-based pseudo-FP64 implementations can
replace specific double-precision operations without unacceptable changes.

- **Unit test:** call an individual shader function with controlled inputs and
  compare its result against an independent reference.
- **Integration test:** call a shader procedure with its real subordinate
  functions and required resources, and verify its observable outputs.
- **Compatibility test:** continue to compile standalone shaders and presets
  with RetroArch. These remain separate from behavioral tests.

The reference implementation is Vulkan. At this stage D3D is covered by the
existing compilation tests, not by a second execution backend. A Vulkan pass
does not prove D3D numerical or visual equivalence. The new integration tests
exercise procedures, not multi-pass preset chains; existing preset compilation
continues to cover that level of structural integration.

This is an implementation plan, not a claim that the infrastructure or
numerical guarantees already exist.

## Coverage priorities

Prioritize coverage in this order:

1. **Nightly compilation parity:** use the existing single-shader and preset
   compilation harnesses to identify and resolve differences across the
   supported nightly Vulkan and Windows D3D12 paths.
2. **Stable compilation parity:** apply the same focused coverage to stable
   Vulkan and Windows D3D12, tracking stable-specific limitations separately.
3. **Legacy-to-send contract migration:** protect shared contract semantics
   while consumers move from legacy calculations to send-texture data.
4. **Timing system:** cover profile selection, field and raster timing,
   phase, and precision-sensitive boundaries using the profile JSON as the
   source of truth.
5. **Pure functions:** cover individual computations, especially precision and
   edge cases not already exercised by higher-priority cases.
6. **Precomputation procedures:** cover state construction and shared
   precomputations, including send-related procedures.
7. **Render procedures:** cover rendering decisions, resource accesses, and
   output values with controlled inputs.
8. **All other coverage.**

Compilation parity means matching successful compilation and intended formats
across corresponding supported shaders, presets, backends, and releases, not
merely matching log messages. Record unsupported or blocked cases explicitly;
an expected failure is not parity. Compilation checks do not prove numerical
correctness.

These are coverage priorities, not strict gates: implement the minimum
infrastructure and lower-level tests required to support a higher-priority
case, and add focused regression coverage when changing behavior. A case may
serve multiple priorities, such as a timing function needed for migration.
Use one-shader or one-preset runs where possible rather than repeatedly running
the full compilation matrix. Differential precision cases support compilation
parity, migration, and timing coverage in that order where applicable.

## Current starting point

- [`tests/harness/build-shader-presets.py`](../tests/harness/build-shader-presets.py)
  creates standalone compilation presets, stages source and generated includes,
  and writes development output under `var/`.
- [`tests/harness/compile-retroarch.py`](../tests/harness/compile-retroarch.py)
  launches RetroArch and checks logs. Its success criterion does not read
  shader results, so it cannot serve as the behavioral reference.
- [`scripts/generate_timing_profiles.py`](../scripts/generate_timing_profiles.py)
  generates runtime timing includes from
  [`presetdata/timing-profiles.json`](../presetdata/timing-profiles.json).
  The similarly named file under `shaders/include/` contains IDE declarations,
  not the runtime implementation.
- Precision-sensitive contract functions are split between
  [`contract-timing.inc`](../shaders/include/contract-timing.inc),
  [`contract-storage-api.inc`](../shaders/include/contract-storage-api.inc),
  [`contract-phase.inc`](../shaders/include/contract-phase.inc), and their
  focused companion modules. Procedures such as
  [`display_ycc_sample`](../shaders/include/display-ybr-filter.inc)
  compose several helpers and read actual textures.
- Opt-in Vulkan compute tests execute production include code and check
  profile-derived raster boundaries. A focused offscreen fragment harness
  also exercises an actual RGBA32F timing send and selected consumers; see
  [stage 3 feedback](p64/PSEUDO64_STAGE3_REPORT.md#texture-and-consumer-evaluation).
  Its extended storage-buffer input mode lets fragment experiments provide
  parameters alongside the fixed-size RGBA32F producer row while retaining
  the normal rendered-output size.
  These harnesses do not yet provide general Slang extraction, a production
  pseudo-FP64 implementation, or D3D numerical execution.
- Test-only FP32 raster-boundary and integer-limb modular-arithmetic
  prototypes and differential experiments are documented in the
  [nightly compatibility investigation](RETROARCH_NIGHTLY_COMPATIBILITY.md#initial-gpu-prototype-uniform-raster-boundaries).
  They cover only bounded operations; the remaining differential precision work
  below is still needed.

## Proposed architecture

Use Python `unittest` for fixtures, independent expected values, selection, and
reporting. Add a small native Vulkan runner that accepts compiled SPIR-V and
explicit test inputs, dispatches or draws on the GPU, and returns raw results.
The host program performs no shader math and does not translate shader code to
C++; the implementation under test is GLSL executed by Vulkan.

Proposed layout:

```text
tests/
  harness/
    shader-extract.py         # source preparation and function extraction
    vulkan-runner.c           # Vulkan execution and readback
    vulkan-tests.py           # compilation, caching, and runner interface
  shadercases/
    unit/                     # test adapters and deterministic fixtures
    integration/              # procedure adapters and resource fixtures
  test_shader_extraction.py   # parser and source-preparation tests
  test_shader_unit.py         # GPU function tests
  test_shader_integration.py  # GPU procedure tests
```

These are proposed names, not existing commands or files. Keep test adapters
small: they specify a source, exact target signature, stage, inputs, resources,
and how to serialize outputs. They must call the extracted production function
or procedure, not a rewritten copy.

## Parse, extract, and prepare valid GLSL

1. Stage the shader sources and configuration needed by the selected case.
   Run the existing generators into the staged `var/` tree, including timing
   and filter includes. Never compile the IDE-only timing declarations.
2. Resolve and expand RetroArch Slang `#include` and `#pragma include_optional`
   consistently with the production path, preserving include order, guards,
   optional-file behavior, and configuration macros. Missing required includes,
   cycles, or unsupported directives are errors. An absent optional file must
   not make an otherwise required include silently succeed.
3. Split `.slang` sources into universal declarations plus the requested
   `#pragma stage` section *after* resolving stage markers in included
   `.slang` wrappers. `.inc` sources may supply universal declarations only.
   Strip Slang-only metadata such as `#pragma name`, `format`, and `parameter`;
   retain the definitions and values those declarations actually depend on.
4. Preprocess the selected stage and configured macros with glslang rather than
   implementing a second macro language. Adapt the expanded Slang include
   syntax as necessary. Preserve a source-ID-to-path/line map for diagnostics;
   maintain one valid `#version` and required extensions in the generated GLSL.
5. Parse the preprocessed GLSL with a real GLSL syntax parser. Evaluate a
   pinned tree-sitter GLSL grammar and its Python bindings for Windows and
   Linux before adopting them; syntax parsing alone does not resolve GLSL
   overloads or types. Do not rely on regex or brace counting for extraction.
6. Locate the requested function by file, name, and full signature. Retain its
   body unchanged and compute a conservative transitive closure of called
   functions, overloads, structs, constants, arrays, and global declarations.
   Preserve declaration order and needed prototypes. Retaining all same-name
   overloads is acceptable when safe; ambiguous targets, unsupported constructs,
   or unresolved dependencies must fail with a source location, not be replaced
   by success-shaped stubs.
7. Remove the original entry point and unrelated stage interfaces and resources
   only when they are not in the dependency closure. Keep real dependencies;
   map required uniforms, push constants, buffers, and samplers to explicitly
   declared fixture bindings. Do not rewrite the subject's arithmetic or
   replace its callees.
8. Add a generated entry point and compile to SPIR-V with `glslangValidator`.
   Validate SPIR-V with `spirv-val` when available and require it in the
   designated validation environment. Record compiler diagnostics and the
   generated source mapping on failure.

Parser tests must cover comments and strings, nested includes, guards and
conditionals, optional includes, stage wrappers, overloads, structs, arrays,
prototypes, globals, generated includes, and missing or ambiguous symbols.
Include a fixture whose unrelated declarations would be invalid in the test
stage, demonstrating that extraction actually removes them. Also check that a
changed dependency invalidates the compiled result.

## Vulkan runner

Build the runner once per toolchain and cache the binary under `var/`. Use the
Vulkan loader and headers from an installed SDK or system development package;
do not depend on a sibling RetroArch checkout. The Vulkan SDK is now installed
on the development machine. During implementation, verify that the build
environment can locate its headers, libraries, loader, and shader tools, and
document the actual prerequisites. SDK installation alone does not establish
that the selected GPU supports `shaderFloat64`.

The runner will:

1. Create a headless Vulkan instance and select an explicitly identifiable
   physical GPU and suitable queue. Report device name, vendor, driver, Vulkan
   version, and enabled features. Allow explicit device selection; do not
   silently substitute a software device for the GPU reference.
2. Check required limits, formats, and features before running each case.
   Enable `shaderFloat64` for cases using doubles and check relevant floating
   point controls where a test depends on them. A required unavailable
   capability is an explicit failure in a GPU-required run, not a pass.
3. Create descriptor layouts and pipeline resources from the case's declared
   interface. Use bounded dispatch sizes, staging buffers, explicit image
   layouts and synchronization, and host-visible readback. Flush and invalidate
   non-coherent mapped memory when required; do not assume coherent memory.
4. Use a compute entry point for stage-independent functions and procedures
   that are valid in compute. Provide an offscreen graphics path for functions
   that depend on fragment-stage features, interpolation, or derivatives.
   Do not assume a compute result establishes fragment-stage behavior.
5. Support small deterministic buffer and texture inputs, including the actual
   formats and sampler state required by a procedure. No window, swapchain, or
   RetroArch process is needed.
6. Use bounded fence waits and report timeouts, device loss, validation errors,
   pipeline creation errors, and readback failures explicitly. Run potentially
   problematic cases in an isolated child process; do not reset or kill
   unrelated GPU processes. Avoid unbounded shader loops and large workloads.

Use an explicit, versioned host/runner protocol. Represent raw `float` and
`double` test values as bit patterns rather than JSON decimal numbers when
exact bits or special values matter. Define buffer layout and alignment
explicitly; for example, use `uint` words and explicit bit conversions instead
of assuming C and GLSL struct layouts match. Return raw result words plus
status and diagnostic metadata. Never convert a runner or compiler error into
an empty successful result.

## Oracles and initial cases

Expected results must be independent of the extracted shader implementation.
For timing, derive values from the profile JSON and use integer/rational
arithmetic on the host. Distinguish exact physical reference values from the
existing binary64 operation sequence: a mathematically exact rational answer
and a rounded binary64 answer can differ at a boundary.

### Initial unit cases

- `frame_width_pack` and `frame_width_unpack` (migration and timing): valid-width
  round trips using independently supplied binary64 bit patterns, including the
  supported endpoints and values a two-float representation cannot preserve.
  Test invalid values separately according to the actual API contract.
- `timing_add_mod` and `timing_multiply_mod`: compare supported integer inputs
  against host integer arithmetic, including residues near the modulus and
  values near the documented exact-integer bounds.
- Generated profile getters and `contract_subframe_field_rate`: compare
  selected fixed-clock and rational-clock modes, scan modes, parity, invalid
  modes, and subframe counts against the JSON-derived reference.
- Add other pure-function cases after the migration and timing cases, except
  where they are prerequisites for higher-priority coverage.

### Initial integration cases

- **Migration:** exercise timing-send record encoding and readers with
  controlled textures, including version/size validation, invalid input,
  frame-width transport, and shared `FrameHState` fields. Compare legacy and
  send-derived results only where their semantics and inputs correspond; use
  independent profile-derived expectations where applicable and document
  intentional differences. These are procedure-level tests, not preset chains.
- **Timing:** exercise `raster_position` and `raster_line_range` with the actual
  `raster_clock_start` dependency using uniform, alternating, and
  exceptional-line cases; check samples immediately before, at, and after
  boundaries and round-trip positions. Derive expected geometry from the
  profile JSON. Add phase cases using virtual history from frame count zero.
- **Phase storage:** test bounded offset and normalized cycle-phase values
  through legacy and timing-send storage, transport, and consumers. Phase
  `0.0` and `1.0` are equal; verify both endpoints produce equivalent
  downstream behavior. Include normalization of finite external or older
  stored offsets and explicit nonfinite-input handling. An unwrapped stored
  phase is a design defect, not a legacy result to preserve. No automatic
  preset migration is required: no forward-compatible presets from an
  official release exist.
- **Precomputation:** test state-construction and send-related procedures with
  controlled inputs and observable results, including the boundary and invalid
  cases needed by migrating consumers.
- **Rendering:** for `display_ycc_sample`, bind a small known RGBA32F
  texture and the real helpers. Start with deterministic bypass and invalid-fit
  behavior, then add a controlled filtering case with a separately calculated
  oracle. Match stage, descriptor format, sampler, coordinate origin, and
  configuration macros to the behavior under test.

Include the existing SFC PAL frame-width boundary examples at lines 234 and
237 and exact neighbors around `floor`/`ceil` transitions. Use deterministic
seeds for broader bounded cases. Compare integers and documented exact bits
exactly; use explicitly justified tolerances for approximate filtering or
transcendentals. Check NaN by classification unless its payload is specified,
and test infinities, signed zero, and subnormals only with guarantees supported
by the selected device and shader execution modes.

## Differential precision evaluation

Treat pseudo-FP64 as a candidate, not an assumed binary64 equivalent. Examples
include high/low float expansions, retaining the existing three-float width
representation during arithmetic, and bounded integer or rational arithmetic.
Compare candidate **procedures**, including their real dependencies and
resource accesses, with the current FP64 procedures executed on the Vulkan
GPU. This supplements function tests: a close intermediate value can still
change a later `floor`, `ceil`, branch, sample index, or output.

### Reference and paired execution

- Run the native FP64 and candidate implementations with the same semantic
  inputs, configuration, stage, texture data, sampler state, and execution
  environment. Each path must execute its actual shader code on the GPU;
  report extraction or compilation failures separately from numeric results.
- Keep the original FP64 implementation available as a versioned test-only
  source of truth when production code migrates. Preserve its source and
  provenance as an authored test fixture, not a generated shader or a new
  production shader variant. Generate its required includes under `var/`.
  Record the reference revision and configuration so future edits cannot
  silently change the baseline.
- Supply reference inputs as exact FP64 bit patterns or profile-derived values.
  Encode the candidate's actual FP32 representation separately; report any
  input-encoding loss separately from arithmetic and final-output differences.
  Preserve the words of both representations and outputs in the result.
  Reconstruct split values on the host for comparison, without inserting FP64
  operations into the candidate shader.
- Check the candidate SPIR-V for FP64 types, capabilities, and operations,
  including transitive callees, so an accidental double operation cannot make
  an FP32-only candidate appear viable. Check both versions against an
  independent integer/rational or high-precision oracle where possible,
  derived from timing profile JSON. An FP64 shader is the behavioral baseline,
  not proof that its result equals ideal mathematical timing.
- Preserve the existing failure and skip policy: if the required physical GPU
  or FP64 feature is unavailable, the reference comparison is unavailable,
  not passed. A standalone reference function test can diagnose differences
  before running the paired procedure.

### Inputs, metrics, and decisions

Start with width transport, raster boundaries and positions, field-clock and
phase arithmetic, and timing-send consumers. Exercise all applicable timing
profiles and modes, field parity and transitions, supported value limits, and
deterministic boundary-focused inputs. Include the SFC PAL line 234 and 237
examples and neighboring representable inputs, long-running frame counts,
exceptional lines, and values near integer rounding and branch thresholds.
Add reproducible seeded sampling within documented domains; record the seed,
input bits, profile, and case identity and retain small regression cases for
discovered failures.

Report both counts and representative worst cases, not just averages:

- exact differences in discrete outcomes, including selected lines, clock
  boundaries, branches, validity flags, texture sample indices, and outputs
  whose contracts require exactness;
- absolute and relative numerical errors, with an explicit near-zero policy,
  plus ULP differences where a particular reference format makes them meaningful;
- classifications and raw bits for zeros, non-finite results, and other
  exceptional values; and the observed error range and affected input domain.

Report against both the FP64 baseline and the independent oracle, so a change
from FP64 is not confused with a change from the mathematical reference.
For normalized phase, compare circularly, treating `0.0` and `1.0` as equal;
the acceptance bound is one degree. Report raw bits as diagnostics rather than
counting an endpoint representation difference as a phase error. Flag
non-normalized stored phase as a separate invariant violation even when its
wrapped value is physically equivalent.
Where useful, capture intermediate observable checkpoints to locate the first
divergence without replacing production logic. A known mismatch should produce
an explicit failing regression if it violates a required invariant; exploratory
measurements should clearly report mismatches and never be labeled a pass for
equivalence. Establish acceptance criteria per operation and domain before
adopting a candidate; do not infer general safety from sampled inputs.

Evaluate arithmetic assumptions as part of the candidate: float expansions do
not automatically reproduce binary64 precision or rounding, and contraction,
reassociation, fused operations, and subnormal handling can change results.
The [nightly compatibility investigation](RETROARCH_NIGHTLY_COMPATIBILITY.md)
records that the tested RSLC path emits HLSL `mad` for GLSL `fma`; do not assume
that operation is fused. Compile each candidate with the focused stable and
nightly RetroArch Vulkan and Windows D3D12 checks. Vulkan execution validates
only the Vulkan path; D3D compilation alone does not establish D3D numerical
behavior. Compare cost on the target GPU as a separate consideration before
choosing a representation.

## Caching and reproducibility

Put all retained generated GLSL, SPIR-V, runner binaries, manifests, diagnostics,
and optional Vulkan pipeline caches under `var/`, never `out/` or shader
sources. Standard temporary directories may hold short-lived files.

Key compiled artifacts by source and transitive include contents, generated
data and its inputs, macros/options, target stage, extraction and wrapper
versions, parser version, compiler version and flags, and fixture interface.
Include the reference or candidate identity and its configuration in the key.
Include missing optional files in dependency tracking so creating one
invalidates the cache. Key native binaries by source, compiler, flags, platform,
and ABI; key any driver pipeline cache by device and driver identity. Use
atomic writes and safe concurrent access. A cache miss or rejected cache must
rebuild or fail explicitly; it must never reuse stale results.

Each result should identify the test, source and signature, case inputs or
fixture ID, device/driver, compiler and flags, expected/actual values, and
artifact paths. Preserve generated source and logs for failures. Give a clear
way to select a single case and to disable or rebuild the cache.

## Execution and rollout

1. **Compilation parity:** use existing focused harnesses to assess nightly
   first, then stable, for affected shaders and presets. Track distinct
   compiler and format blockers, expected failures, and untested configurations
   without treating a known failure as passing parity.
2. **Extraction foundation:** implement staging, Slang preparation, parser,
   dependency closure, source maps, and focused host-side extraction tests.
   Verify representative extracted GLSL compiles before introducing GPU math.
3. **Vulkan smoke test:** build the runner and execute a minimal known shader
   on the selected physical GPU, verifying raw buffer readback, device feature
   checks, error paths, and cleanup. Add texture support for migration cases
   and offscreen fragment support when a case requires it.
4. **Migration and timing:** add focused contract/send and timing cases, with
   prerequisite pure-function tests, profile-derived expectations, and
   bit-pattern references. Verify that deliberate mutations fail and cache
   invalidation works. Add paired FP64-versus-FP32 procedure measurements for
   affected candidates, preserving the FP64 reference before migration.
5. **Remaining behavior:** extend pure-function coverage, then precomputation
   and render procedure coverage, followed by other cases. Verify observable
   outputs without replacing production helper logic.
6. **Workflow and CI:** document focused commands in
   [`CONTRIBUTING.md`](../CONTRIBUTING.md). Keep ordinary CPU-only discovery
   usable on machines without Vulkan, with an explicit, visible skip reason.
   Add a separate GPU-required command and job that fail on a missing GPU,
   missing required features, skipped required cases, zero selected cases, or
   runner failure. A software Vulkan device may exercise infrastructure only if
   explicitly selected and labeled; it does not satisfy the physical-GPU
   reference requirement.

Acceptance requires actual GPU readback, independently checked expected values,
reproducible focused execution, accurate diagnostics, and unchanged existing
compilation tests. GPU tests must not report success merely because a shader
compiled or because all GPU cases were skipped. Adopting a pseudo-FP64
candidate additionally requires documented domain-specific acceptance criteria,
differential results against the FP64 baseline and independent oracle, and
focused compilation checks; sampled agreement alone is not a general proof.
