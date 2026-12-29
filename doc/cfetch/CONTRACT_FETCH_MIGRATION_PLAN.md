# Contract Fetch Migration Plan

## Status and scope

Stages 1, 2 and 3 are complete. Applicable production shader graphs use
fragment-only contract fetches with the current
1016 [API](CONTRACT_FETCH_API.md); 1015 is compatibility-only. Fetch supplements
the contract function API rather than replacing it. The PCE prototype and the
pre-`FrameH` send layout are established; their results do not close other
families. No user decision is currently blocking the remaining work.

The [dependency map](CONTRACT_FETCH_DEPENDENCY_MAP.md) defines consumer inputs,
helper changes, timing domains, image bindings and allocations. The
[integration matrix](CONTRACT_FETCH_INTEGRATION_MATRIX.md) defines source
routes, valid domains and test assignments. Record implementation and test
progress there; record exact commands and results in
[Stage 3 evidence](CONTRACT_FETCH_MIGRATION_EVIDENCE.md). The
[handoff discussion](CONTRACT_FETCH_MIGRATION_DISCUSSION.md) retains rationale,
historical results and deferred performance requirements. The
[baseline](CONTRACT_FETCH_BASELINE.md) contains comparison provenance.

Do not treat prior results, skips, XFAILs or package generation as evidence
for an untested revision. Keep legacy comparison paths outside production
until visual verification and deferred performance evaluation are complete;
intermediate packages selecting legacy consumers are not release-ready.

Collecting the full 39-pair matrix evidence and compilation tests can take a
long time, so reuse results as much as possible. Keep results attached to
the exact tested package snapshot. For a later revision, update matrix
evidence only when positive change-propagation analysis finds that a change
reaches a covered route or preset; rerun only the affected rows and preserve
unaffected results with their original revision and package hash. Record the
impact analysis and the reason for each refreshed row. Do not relabel earlier
results as tests of a newer snapshot.

Change source inputs, not generated `out/` or `out-trim/` files.

## Implementation contract

### Send pipeline placement contract

- List all domain-specific send pipelines under `presetdata/pipelines/send/`
  before the system pipeline containing `FrameH`, in dependency order: Timing
  first, then setup sends. Include only sends used by that graph; consumers
  fetch their named outputs later. Migrated routes use `frameh-fetch.slang`;
  legacy routes keep `frameh.slang`. `FrameH` reads the image via `Original`.
- `Source` is the preceding image input, not a setup payload. Preserve image
  pass order, source-relative allocation, actual image sizes, aliases,
  feedback and bypasses. A pre-`FrameH` send cannot depend on a future image
  pass's size; pass size-independent setup and use the actual image size in
  the consumer, or define an explicit valid input contract.

### Precomputation and consumer placement

- Fetches are fragment-only, but do not move former per-vertex precomputation
  into a full-resolution fragment. Keep texture-independent work in vertex
  when practical. Put shared or expensive fetch-dependent precomputations
  in compact, versioned and validated setup sends; split producer variants
  by actual consumer needs. In consumers, fetch/validate setup and retain
  raster-dependent rendering and inexpensive state assembly.
- Preserve timing domain, arithmetic and precision, scan, refresh/subframe,
  alpha, diagnostics and failure behavior. Timing selects the profile once;
  no production consumer fallback or generated-profile lookup replaces its
  send. Reuse shared math and the existing Timing send. Update the API and
  dependency map for any new payload.

## Stage 3: completed implementation and verification

Work proceeded in graph order, using the map and matrix to identify each
source route and its applicable presets. For each family, a reproducible
legacy reference was retained, the candidate and its needed pre-`FrameH`
sends were implemented, computation placement and image/size bindings were
audited, and applicable tests and comparisons were run and recorded. Each
family was marked complete after its exit evidence was recorded.

- [x] Standardize the PCE composite prototype and establish granular
  pre-`FrameH` send pipelines.
- [x] Close system/signal verification. The candidate system graphs select
  Timing-backed sync, noise, bandlimit, modulation/demodulation and filter
  consumers. The SFC, PSX, MD and Neo Geo route and precomputation audit is
  recorded in the evidence. The targeted family runtime and matched legacy
  comparison set passes. The broader 39-pair static-fixture matrix also passes
  on both backends; see [system/signal verification closure](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#system-signal-verification-closure)
  and [the matrix rerun](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#broader-39-pair-matched-comparison-matrix-rerun).
- [x] Finish CV/YC and RGB SD display routes and presentation consumers in
  place. Complete the VGA and other distinct paths, including feedback and
  fitting, and validate the migrated routes. All 39 matched routes passed on
  D3D12 and Vulkan, and all 252 selected full-preset RetroArch compilation
  cases passed across stable/nightly and D3D12/Vulkan; see the [display migration evidence](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#display-migration-in-place-and-verified).
- [X] Complete applicable Famicom migration. No production input selects a Famicom graph,
  so Famicom end-to-end comparison is out of scope; do not create a production graph for it.
- [x] Audit consumers for heavy texel-static computations that can be done in
  vertex shaders or send shaders. Migrate to the appropriate shaders. System,
  CV, sharpening, RGB SD/VGA and YBR filters fetch fixed tap weights or window
  factors. The sharpening vertex stage computes uniform-only gains. See the
  [initial placement audit](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#texel-static-computation-audit)
  and [Kaiser and RF follow-up](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#kaiser-window-and-rf-audit-follow-up).
- [x] Inventory every public contract fetch API entry point against unit tests;
  add and pass tests for uncovered behavior. Prior bounded tests do not
  establish complete API coverage. The [API inventory](CONTRACT_FETCH_INTEGRATION_MATRIX.md#contract-fetch-api-unit-coverage)
  maps all 80 functions to the passing [focused Vulkan tests](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#contract-fetch-api-unit-coverage).
- [x] Implement and pass the single generated-preset sampler-binding graph
  test exactly as specified in [sampler test instructions](CONTRACT_FETCH_SAMPLER_TEST.md).
  Existing standalone catalog tests do not replace it.
- [x] Complete applicable established tests, full runtime compilation and
  matched legacy comparisons for every family. The final candidate's suite
  completed 372 tests with no failures or worker errors (one platform-only
  skip); all 252 selected RetroArch runtime cases and all 39 matched legacy
  preset pairs passed on both backends. The [final Stage 3 evidence](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#final-stage-3-gate-current-candidate-snapshot)
  and [matrix status](CONTRACT_FETCH_INTEGRATION_MATRIX.md#stage-3-final-verification)
  record package identity, family coverage and the Famicom scope exception.

### Stage 3 family status

| Family | Current state | Stage 3 disposition |
| --- | --- | --- |
| PCE composite | Consumer/professional send routes render and compare on both backends | Applicable tests and full runtime compilation passed; all five PCE matrix presets passed matched comparisons |
| SFC/PSX/MD/Neo Geo system/signal | Timing and setup routes are implemented. The placement and binding audit includes the RF transmit send. | Applicable tests, full runtime compilation and all matched rows passed |
| CV/YC SD display | Production display routes select fetch consumers in place; final package matrix covers the candidate presets and paired routes. | No family-specific work remains. |
| RGB SD/VGA | Compact clamp/filter sends and in-place presentation fetch routes are implemented. The final matrix includes PC-KD863G and Teradrive. | No family-specific work remains. Preserve `RGBFilterInput`. |
| Famicom RGB/YC/TTL | `famicom-rgb` active-left fixed. Standalone shader evidence covers both RetroArch releases/drivers and both librashader backends. | Reuse standalone evidence; no production input selects a Famicom graph, so paired graph comparison is excluded |
| IQ/RF | IQ consumers and PCE RF candidates implemented; PCE routes are in the final runtime and matched matrix | Applicable tests and full runtime compilation passed; all matched rows passed |
| Presentation/post | Fetch-based FrameV, phosphor and beam are selected by the production display graphs; matched static-fixture comparisons and full-preset compilation pass | No family-specific work remains. |
| Timing-independent nodes | No fetch required | Preserve bindings and allocations in migrated graphs |

The [evidence](CONTRACT_FETCH_MIGRATION_EVIDENCE.md) contains per-route counts,
commands, historical failures and limitations. In particular, VGA render
checks resolved the tested `Phosphor3Feedback` alias conflict; they are not
matched legacy comparisons. Famicom standalone tests are not graph coverage.

## Stage 3: execution and verification

Run from the repository root in the project virtual environment. Set up Python
dependencies, GPU prerequisites and RetroArch configuration using
[contributor testing instructions](../../CONTRIBUTING.md#tests),
[Vulkan setup](../../CONTRIBUTING.md#vulkan-shader-execution-tests) and
[RetroArch setup](../../CONTRIBUTING.md#retroarch-preset-compilation). For
librashader setup, Windows runtime DLL paths, fixtures and comparison behavior,
use the [librashader guide](../LIBRASHADER_COMPATIBILITY_TESTING.md).

1. Run focused tests during each change, then run the full established suite
   with Vulkan explicitly enabled and build the package:

   ```powershell
   $env:SCANLINE_VULKAN_TESTS = '1'
   .\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
   .\.venv\Scripts\python.exe build.py --lint-shaders --strict-structure
   ```

   Run the API suite and the new sampler test directly while developing:
   `.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_contract_fetch_api.py" -v`
   and the command in the [sampler test instructions](CONTRACT_FETCH_SAMPLER_TEST.md).
   Audit all API entry points, not just the existing test file. Resolve missing
   dependencies, GPU skips and failures; an earlier global-Python discovery run
   had missing imports and is not full-suite evidence.
2. Run the full preset matrix with
   `.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend retroarch`
   and separately with `--backend librashader`. Cover D3D12 and Vulkan;
   RetroArch must cover supported stable and nightly releases. Use `--dry-run`
   to audit selection, configure all applicable systems and resolve mapping
   warnings rather than silently accepting skipped presets.
3. Generate all standalone shader harnesses with
   `.\.venv\Scripts\python.exe tests\harness\build-shader-presets.py`, then
   run each applicable release/driver configuration with both runtimes as
   described in [single-shader compilation](../../CONTRIBUTING.md#single-shader-compilation)
   and the [librashader standalone example](../LIBRASHADER_COMPATIBILITY_TESTING.md#running-tests).
   Match each `retroarch.shaders-<release>-<driver>.json` to its target;
   librashader's `--release` does not select a different runtime.
4. For each applicable candidate/reference pair and valid mode, run the
   [matched comparison procedure](../LIBRASHADER_COMPATIBILITY_TESTING.md#running-tests)
   on D3D12 and Vulkan. For example, repeat the following for `vulkan`:

   ```powershell
   .\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --portable-config var\cfetch-display-inplace-merged\config.json --system pce --preset candidate\presets\consumer\pceav.slangp --compare-preset legacy\presets\consumer\pceav.slangp --driver d3d12
   ```

   Require central-10% mean-sRGB CIEDE2000 <= 1. Use static fixtures and
   matching settings; preserve PNGs, logs and measurement sidecars. Other
   graph/consumer-procedure regression gates, live RetroArch captures and
   stronger full-image/temporal comparisons are out of scope.
5. Record revision, routes, profile/mode/scan, dimensions, settings, formats,
   commands, backend/release results, comparison values and artifact locations.
   Record any failure, skip, XFAIL or missing resource with an owner and next
   action; none counts as a pass. Ask for a decision if an actual exception
   requires changing the agreed scope or acceptance criteria.

**Stage 3 exit:** all in-scope graphs use the fetch contract with the required
precomputation placement and image/size bindings. Applicable established tests,
full RetroArch/librashader compilation on both backends, the sampler graph test,
matched legacy comparisons and unit coverage of the entire API pass. Evidence
is recorded by family; Famicom end-to-end comparison remains excluded.

## Stage 4: compile and visually verify

- [ ] Complete and record a verification row for each migrated family:
  revision, routes/presets, valid profile/mode/scan pairs, fixture dimensions,
  settings, tests, runtime/backend/release outcomes and paired PNG results.
- [ ] Confirm the tests and all applicable comparisons pass at the
  agreed threshold; exceptions need dispositions and do not close Stage 4.
  Live captures and stronger visual gates remain out of scope. Do not rerun
  tests if sufficient evidence is already available.

**Stage 4 exit:** established and complete API unit tests, sampler graph test,
full runtime compilation and applicable matched legacy comparisons pass on
the required backends; evidence is complete. Performance is not a Stage 3 or
Stage 4 gate.

## Stage 5: production cutover and cleanup

- [ ] After each family meets Stage 4 and the [deferred performance policy](CONTRACT_FETCH_MIGRATION_DISCUSSION.md#deferred-performance-evaluation),
  remove remaining obsolete legacy paths and FrameH fallback. Production
  presets migrate in place; legacy comparisons use separate historical builds.
- [ ] After visual and performance evaluation, retire comparison paths and
  obsolete timing transport while preserving reusable math.
- [ ] Update user/contributor documentation and inventory; rebuild full and
  trimmed packages, inspect actual contents and indirect references, and rerun
  affected tests and compilation checks.

**Stage 5 exit:** no production package selects legacy shaders; family evidence
and performance dispositions are complete, comparison paths are retired, and
the final builds and relevant checks pass.
