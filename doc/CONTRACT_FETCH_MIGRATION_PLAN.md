# Contract Fetch Migration Plan

## Goal and scope

Define a standard contract fetch API for fragment-stage access to send
textures, supplementing rather than replacing the existing contract function
API. Expand the [PC Engine prototype](PCE_TIMING_SEND_PROTOTYPE_PLAN.md) to
all applicable production shaders and presets, and retire `legacy-*`
shader paths from production.

The prototype is a starting point, not the current specification: its plan
describes timing payload version 1014, while the implementation now uses
version 1015. Use the current sources and
[precision acceptance](p64/PSEUDO64_ACCEPTANCE.md), not historical payload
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

### 1. Inventory and baseline

- [ ] Map every `legacy-*` shader, the FrameH legacy fallback, other
  profile-reading consumers, their callers and all affected production preset
  families and output packages. Include composite, S-Video, RGB, VGA, IQ,
  Famicom and PC Engine paths; discover any others from the actual preset
  graph. Identify timing-independent passes that need no fetch.
- [ ] Record existing sends, payloads, dependencies, supported profile/mode and
  parameter domains, and missing data or consumers. In particular, account for
  the prototype's one-exception limit; do not silently narrow supported
  production behavior. Timing profile 0 is not intended to be used. It may be
  ignored, but its usage should not cause a shader to crash.
- [ ] Preserve reproducible baseline presets and shaders outside production
  packages. Record revision, generated graphs, settings and representative
  visual and performance baselines. Include both consumer and professional
  PC Engine composite presets and representative presets for the other
  families, progressive and interlaced modes, regions and VGA where applicable.
- [ ] Before comparison, record the case matrix, image comparison method,
  acceptable numerical/visual differences, and performance measurement and
  regression decision criteria. Use the existing precision acceptance where
  applicable; resolve any changed behavior or new tolerance explicitly.

**Exit:** every affected path has an owner in the migration matrix, a baseline
and a planned validation case; gaps and unsupported configurations are explicit.

### 2. Define and prove the fetch contract

- [ ] Specify send ownership, inputs, aliases, formats, dimensions, record
  layouts, versions, valid domains, precision and failure behavior. Define
  focused public fetch accessors so consumers do not depend on texture offsets
  or packing. Document which accessors require a validated texture and retain
  the contract function API for appropriate vertex/local computations.
- [ ] Generalize the existing timing and setup sends only as needed for all
  supported consumers. Transport actual raster exception data and preserve
  field, subframe, mode-switch, phase and rate semantics. Define and test
  profile-0 handling rather than assuming the prototype or P64 evaluation
  scope decides its production support.
- [ ] Specify producer ordering and lifetime, exact texel reads, size/version
  checks and invalid-data diagnostics. Preserve real image inputs, aliases,
  sizes, output scales and feedback when inserting a send; a send becomes the
  next pass's `Source`. Keep checks dependent on actual image allocations in
  the consumer when those sizes are not available to the sender.
- [ ] Extend the existing Vulkan unit and texture-backed integration tests to
  exercise actual producers and accessors against independent profile-derived
  references. Cover packing, invalid size/version/data, boundaries, raster
  exceptions, parity/interlace, subframes, mode changes and supported parameter
  extremes. Test changes to setup sends as well as `Timing`.

**Exit:** the API and payload contract are documented and exercised on GPU
for their stated domains; unsupported cases fail explicitly, not as plausible
data. Vulkan evidence is not claimed as D3D numerical verification.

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

### 4. Compile, visually verify and measure

- [ ] Run `python -m unittest discover -s tests -p "test_*.py" -v`, with
  `SCANLINE_VULKAN_TESTS=1` in the documented GPU environment, and run
  `python build.py --lint-shaders --strict-structure`. Resolve failures and
  account for skips. Use focused tests during each migration step.
- [ ] Build and exercise affected standalone shaders and preset matrices with
  the existing RetroArch compilation harness on supported stable/nightly
  Vulkan and Windows D3D12 configurations; use librashader cases where
  supported. Record failures, unmapped presets, expected failures and skips
  separately; none establishes successful coverage.
- [ ] Compare matching legacy and migrated outputs in the agreed visual
  matrix, including live RetroArch mode changes, interlace, subframes,
  feedback and menu controls where applicable. Record settings, images,
  observations and dispositions for every difference. Librashader's
  center-spot check is a smoke test, not a visual equivalence test.
- [ ] Compare production-representative legacy and migrated graphs on
  representative hardware using the same inputs and settings. Record repeated
  cold/warm compile times separately from GPU pass/frame timings, plus pass
  counts, resource usage and relevant driver/frontend details. Include the
  added sends and synchronization costs; harness elapsed/compile markers are
  not GPU timings. Investigate regressions against the agreed criteria and
  record the decision and limitations before removing the baseline.

**Exit:** compilation, behavioral, visual and performance evidence meets the
recorded criteria for each family; any exception has an explicit disposition.
Compilation alone does not establish visual or numerical correctness.

### 5. Production cutover and cleanup

- [ ] Remove all production preset references to `legacy-*` shaders and the
  FrameH legacy consumer fallback. Ensure full and trimmed packages do not
  contain or select legacy shaders, including indirectly referenced assets.
  Verify generated graphs and package contents rather than only source names.
- [ ] After both visual verification and performance evaluation are complete,
  remove the retained legacy comparison paths and obsolete transport code;
  keep shared calculations still needed by send producers or other consumers.
- [ ] Update user/contributor documentation and the migration inventory.
  Rebuild and rerun affected tests and package/compilation checks after
  cleanup; record final commands, results and any accepted limitations.

**Exit:** no production package or preset ships or selects legacy shaders;
all supported preset families have migration and verification evidence, the
comparison paths have been retired, and the final build and relevant checks pass.
