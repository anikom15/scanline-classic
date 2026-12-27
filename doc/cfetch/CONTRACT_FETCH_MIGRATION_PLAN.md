# Contract Fetch Migration Plan

## Goal and scope

Define a standard contract fetch API for fragment-stage access to send
textures, supplementing rather than replacing the existing contract function
API. Expand the [PC Engine prototype](../PCE_TIMING_SEND_PROTOTYPE_PLAN.md) to
all applicable production shaders and presets, and retire `legacy-*`
shader paths from production.

The prototype is a starting point, not the current specification: its plan
describes timing payload version 1014, while the implementation now uses
version 1015. Use the current sources and
[precision acceptance](../p64/PSEUDO64_ACCEPTANCE.md), not historical payload
descriptions, as the baseline.

Keep legacy shaders and a reproducible legacy preset path for comparison until
visual verification **and** performance evaluation are complete. They are
development references, not production deliverables. Intermediate migration
states that still package or reference legacy paths are not release-ready.
Do not remove legacy code needed by the sender merely because it has
`legacy` in its name; distinguish reusable computations from legacy consumers.

## Progress and gates

Mark a phase complete only when its exit criteria are met and its evidence and
remaining limitations are recorded. A skipped or blocked test is not a pass.
Use source inputs, not hand-edited generated output.

**Snapshot:** Stage 1 is complete (4/4 checkboxes); Stage 2 has 1/5 complete,
with review blockers to resolve before Stage 3. Stages 3-5 are open. At the
reconciled revision, 39 of 41 preset inputs select legacy shaders and two use
the PCE send prototype. The full and trimmed generated package graphs were
rebuilt and checked for legacy references. Six PCE consumer spot and six PCE
professional spot comparisons passed; broader migration comparisons remain
open. See the
[handoff discussion](CONTRACT_FETCH_MIGRATION_DISCUSSION.md) and its supporting
evidence for scope and limitations.

### 1. Inventory and baseline

- [x] Map every `legacy-*` shader, the FrameH legacy fallback, other
  profile-reading consumers, their callers and all affected production preset
  families and output packages. Include composite, S-Video, RGB, VGA, IQ,
  Famicom and PC Engine paths; discover any others from the actual preset
  graph. Identify timing-independent passes that need no fetch.
- [x] Record existing sends, payloads, dependencies, supported profile/mode and
  parameter domains, and missing data or consumers. In particular, account for
  the prototype's one-exception limit; do not silently narrow supported
  production behavior. Timing profile 0 is not intended to be used. It may be
  ignored, but its usage should not cause a shader to crash.
- [x] Preserve reproducible baseline presets and shaders outside production
  packages. Record revision, submodule revisions, build environment, generated
  graphs, settings and available visual baseline outputs. Include both consumer
  and professional PC Engine composite presets and source references for the
  other families, progressive and interlaced modes, regions and VGA where
  applicable. Current legacy test output images are baseline references, not
  images requiring comparison with themselves.
- [x] Before comparison, record the case matrix and settings. Compare the
  average sRGB colors in the central 10% of matched librashader PNGs with
  CIEDE2000 <= 1, using the harness documented in
  [librashader testing](../LIBRASHADER_COMPATIBILITY_TESTING.md). Use existing
  precision acceptance where applicable; resolve any changed behavior explicitly.

**Exit:** every affected path has an owner in the migration matrix, a
reproducible source baseline and a planned validation case; gaps and
unsupported configurations are explicit. Stage 4 records specific settings
and uses the corresponding legacy output as the reference for each comparison.

### 2. Define and prove the fetch contract

**Architecture:** Each contract fetch is independently callable and must not
call another contract fetch, including through a helper. Fetches sample
textures using coordinates; coordinate helpers may call contract fetches and
provide their results to callers for subsequent fetches. Keep the resulting
dependency flow acyclic.

Compute fetch-independent dependencies in the vertex shader when possible,
build state there and pass it to the fragment shader. In the fragment shader,
perform contract fetches and dependencies that require them before rendering
procedures that use their results. Fast exits, including bypasses, may precede
the fetches. Do not perform contract fetches in the vertex shader.

Limit repeated fetches of the same data by reusing results within a fragment
where practical. Prefer repeated fetches over expensive computation or
branching introduced solely to avoid them.

Use documented preconditions to avoid repeated validation: fetches may trust
inputs guaranteed by stable helpers, while callers validate external inputs
and texture state at the appropriate boundary. Select coordinate conventions
and bounds handling for speed on the target backends, while preserving
correctness in the supported domain; measure alternatives where feasible.

- [x] Specify send ownership, inputs, aliases, formats, dimensions, record
  layouts, versions, valid domains, precision and failure behavior. Define
  focused public fetch accessors so consumers do not depend on texture offsets
  or packing. Define coordinate units, bounds, helper guarantees and caller
  preconditions without duplicating checks.
  Document which accessors require a validated texture and retain the contract
  function API for appropriate vertex/local computations.

  Draft evidence: [Contract Fetch API Draft](CONTRACT_FETCH_API.md) defines the
  `cfetch_` include surface and validation boundaries for `Timing`,
  `SystemSetup`, and `DisplaySetupYC`. It defines version 1016 with the full
  raster exception catalog, 1015 compatibility behavior, consumer-owned error
  handling, and room for additional setup sends. Producer implementation and
  Vulkan proof remain owned by the remaining Stage 2 checkboxes.
- [ ] Map fetch and helper dependencies and their shader stages; verify that
  fetches remain independent, vertex-to-fragment state preserves required
  precision and interpolation, and rendering follows the architecture above.
  Account for the prototype's currently composed send-read accessors.

  Mapped evidence: [Contract Fetch Dependency
  Map](CONTRACT_FETCH_DEPENDENCY_MAP.md) separates Timing, SystemSetup and
  DisplaySetupYC dependencies, states and stage placement. It records the
  full-exception state boundary, composed-accessor risks, direct-profile
  surfaces and UI/preset-bounded validation scope.
- [ ] Generalize the existing timing and setup sends only as needed for all
  supported consumers. Transport actual raster exception data and preserve
  field, subframe, mode-switch, phase and rate semantics. Profile 0 is not a
  supported timing profile and may be ignored, but must not crash the shader.

  Implemented evidence: `send-timing.slang` now publishes 1016 fixed 64-texel
  timing-send capacity, with records 0-10 as fixed state and actual exception
  `(line, delta)` records at texel 11 onward. Record 5 carries exception count
  and offset 11, while 1015 remains a 11-texel compatibility reader. Setup
  sends accept both 1015 and 1016 through the generalized timing validation
  helper and retain their existing exact-size setup payloads. The Vulkan
  timing texture suite passed 12 tests after the 1016 transport update.
- [ ] Specify producer ordering and lifetime, exact texel reads, size/version
  checks and invalid-data diagnostics. Preserve real image inputs, aliases,
  sizes, output scales and feedback when inserting a send; a send becomes the
  next pass's `Source`. Keep checks dependent on actual image allocations in
  the consumer when those sizes are not available to the sender.

  Documented evidence: [Contract Fetch Dependency
  Map](CONTRACT_FETCH_DEPENDENCY_MAP.md) now records Timing, SystemSetup and
  DisplaySetupYC producer lifetime, pass ordering, Source semantics, exact
  texel ownership and invalid-data boundaries. The PCE send graph allocates
  Timing at 64 x 1, SystemSetup at 3 x 1 and DisplaySetupYC at 8 x 1. Setup
  producers now use `cfetch_timing_*` accessors rather than deprecated timing
  send readers.
- [ ] Extend the existing Vulkan unit and texture-backed integration tests to
  exercise actual producers and accessors against independent profile-derived
  references. Cover packing, invalid size/version/data, boundaries, raster
  exceptions, parity/interlace, subframes, mode changes and supported parameter
  extremes. Test changes to setup sends as well as `Timing`.

  Implemented evidence: the timing texture suite now covers public 1016
  exception-tail accessors for the catalog-backed SFC NTSC/PAL cases and a
  zero-exception PCE case, plus the real `send-system-setup` producer and the
  existing real `send-display-setup-yc` producer. The suite passed 14 tests
  under `$env:SCANLINE_VULKAN_TESTS='1'`. Coverage remains bounded to UI
  parameter ranges and source catalog/real-preset domains; no out-of-range
  manual parameter sweep was added.

**Exit:** the API and payload contract are documented and exercised on Vulkan
for their stated domains; invalid supported-profile data fails explicitly.
Vulkan evidence is not claimed as D3D numerical verification.

Stage 2 review: exit is **not met**. The API, payload and dependency documents
are bounded to valid UI/catalog/preset inputs; the 1016 timing producer and
selected accessors and setup producers are exercised by the focused suite. The command
`$env:SCANLINE_VULKAN_TESTS='1'; python -m unittest discover -s tests -p 'test_vulkan_timing_texture.py' -v`
passed 14 tests, but other relevant GPU regressions fail and required contract
coverage is missing. Resolve the five [review blockers and acceptance
steps](CONTRACT_FETCH_MIGRATION_DISCUSSION.md#stage-2-review-blockers) before
Stage 3. D3D12 numerical verification is not claimed.

### 3. Migrate by pipeline family

- [ ] Migrate the PC Engine composite prototype to the standardized API first;
  compare each migrated consumer with the retained baseline. Resolve its
  FrameH fallback and any prototype-only limitations before broad rollout.
- [ ] Migrate system, signal and display consumers in dependency/graph order
  across the remaining preset families, including pixel and DSP noise, sync,
  bandlimit, YC modulation/demodulation, clamp and display filtering.
- [ ] Migrate presentation consumers (`framev`, phosphor and beam) and VGA or
  other distinct paths. Preserve scan/interlace and refresh behavior, bypasses,
  source dimensions, alpha, feedback, texture-fit diagnostics and precision
  requirements. Do not introduce sends for timing-independent work merely
  to make paths uniform.
- [ ] For each family, update source pipeline/preset definitions and add
  focused GPU unit/integration regressions using the actual production
  procedures. Compare discrete decisions and boundary-sensitive values against
  independent references and the accepted precision contracts; document
  intentional differences. Track each shader and preset in the matrix.

**Exit:** every in-scope production graph uses the fetch contract where
required, no production consumer relies on a legacy fallback or direct
generated-profile lookup in place of its send, and focused behavioral tests
pass for each migrated family. Profile selection remains in its producer.

### 4. Compile and visually verify

- [ ] Run `python -m unittest discover -s tests -p "test_*.py" -v`, with
  `SCANLINE_VULKAN_TESTS=1` in the documented GPU environment, and run
  `python build.py --lint-shaders --strict-structure`. Resolve failures and
  account for skips. Use focused tests during each migration step.
- [ ] Build and exercise affected standalone shaders and preset matrices with
  the existing RetroArch compilation harness on supported stable/nightly
  Vulkan and Windows D3D12 configurations; use librashader cases where
  supported. D3D12 requires compilation and visual checks, not Vulkan unit or
  integration tests. Record failures, unmapped presets, expected failures and
  skips separately; none establishes successful coverage.
- [ ] Compare matched legacy and migrated librashader PNGs for all valid
  progressive/interlaced modes in the agreed matrix. Record settings, images,
  CIEDE2000 values and dispositions for differences. Live RetroArch captures
  are not required. The spot comparison does not establish full-image or
  temporal equivalence; cover applicable timing, feedback and subframe
  behavior with the Vulkan tests.

**Exit:** compilation, Vulkan behavioral and D3D12 visual evidence meets the
recorded criteria for each family; any exception has an explicit disposition.
Compilation alone does not establish visual or numerical correctness.

Performance comparison is deferred. Automate repeated compile-time comparisons
when evaluated, recording cache conditions, environment, samples and median
separately from startup-inclusive harness timings. Frame-time comparison is not
automated by the existing harness; do not treat compile-time markers as GPU
frame timings. The observed PCE/send performance wash and mask bottleneck are
preliminary observations, not results for every graph. Retain the comparison
paths until the deferred evaluation is complete.

### 5. Production cutover and cleanup

- [ ] Remove all production preset references to `legacy-*` shaders and the
  FrameH legacy consumer fallback. Ensure full and trimmed packages do not
  contain or select legacy shaders, including indirectly referenced assets.
  Verify generated graphs and package contents rather than only source names.
- [ ] After both visual verification and performance evaluation are complete,
  remove the retained legacy comparison paths and obsolete transport code;
  keep shared calculations still needed by send producers or other consumers.
  The deprecated `timing-send-read.inc`, `timing-send.inc`, and
  `timing_send_*` compatibility helpers are obsolete transport code and must
  be removed with the retained legacy consumers unless shared calculations
  remain independently needed.
- [ ] Update user/contributor documentation and the migration inventory.
  Rebuild and rerun affected tests and package/compilation checks after
  cleanup; record final commands, results and any accepted limitations.

**Exit:** no production package or preset ships or selects legacy shaders;
all supported preset families have migration and verification evidence, the
comparison paths have been retired, and the final build and relevant checks pass.
