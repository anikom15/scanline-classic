# Contract Fetch Migration Plan

## Status and scope

**All stages are now complete and closed.** The below status remains as historical reference.

Stages 1, 2 and 3 are closed. Applicable production graphs use fragment-only
contract fetches with the 1016 [API](CONTRACT_FETCH_API.md). Version 1016 is the
only supported timing version. Fetch supplements the contract function API. Production
presets migrate in place; historical packages provide the legacy comparison.

Stage 4 is **closed**. The Stage 5 performance review is complete for this
migration. Stage 5 remains **open** for cutover, cleanup and final validation.
The [Stage 4 reconciliation](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#stage-4-evidence-reconciliation)
ties the results to the current package and all applicable routes. No user
decision is currently blocking the remaining work.

Start with the [Stage 3 closure and rerun guide](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#stage-3-closure-and-rerun-guide),
the [route and domain matrix](CONTRACT_FETCH_INTEGRATION_MATRIX.md), and the
[dependency map](CONTRACT_FETCH_DEPENDENCY_MAP.md). The
[discussion](CONTRACT_FETCH_MIGRATION_DISCUSSION.md) retains historical
rationale and the [original profiling policy](CONTRACT_FETCH_MIGRATION_DISCUSSION.md#deferred-performance-evaluation).
Stage 5 below defines the current scope. The
[baseline](CONTRACT_FETCH_BASELINE.md) records comparison provenance.

Keep preserved comparison packages outside production as evidence. Production
release packages must select migrated consumers. Make cutover changes in the
source inputs and regenerate `out/` and `out-trim/`.

### Evidence reuse

The final Stage 3 package at worktree revision `9d6d0d6` contains 401 files and
has package-tree SHA-256
`6074216902d8e8e990a499c8d48983204ec1ade4d698f052c926da4734a2f703`.
Its [gate record](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#final-stage-3-gate-current-candidate-snapshot)
reports 372 tests with one platform-only skip and 39 matched preset pairs (805
cases on each of D3D12 and Vulkan). Its RetroArch log has 252 passes in total
across stable, nightly, D3D12 and Vulkan. The API inventory covers
80 functions and the generated-preset sampler graph test passed. The record
distinguishes the package snapshot from later build/test changes and records
their focused follow-up; do not attribute an earlier test run to those edits.

Reuse results only with their tested revision and package hash. For a later
revision, perform and record change-propagation analysis; refresh affected
routes, presets and checks, and retain unaffected results with their original
identities and the reason they remain applicable. Do not relabel old results
as tests of a newer snapshot. A skip, XFAIL, unavailable resource or package
build alone is not a pass; record any unresolved item with an owner and action.

## Implementation contract

### Send pipeline placement contract

List domain-specific send pipelines under `presetdata/pipelines/send/` before
the system pipeline containing `FrameH`, in dependency order: Timing first,
then only the setup sends used by the graph. Consumers fetch named sideband
outputs; `Source` remains the preceding image input. `FrameH` is
`frameh-fetch.slang` and reads the image via `Original`.

Preserve image pass order, source-relative allocation, actual image sizes,
aliases, feedback and bypasses. A pre-`FrameH` send cannot depend on a future
image pass's size: pass size-independent setup and use actual image size in
the consumer, or define an explicit valid input contract.

### Precomputation and consumer placement

Fetches are fragment-only, but former per-vertex precomputation must not move
wholesale into a full-resolution fragment. Keep texture-independent work in
vertex when practical; place shared or expensive fetch-dependent work in
compact, versioned and validated setup sends, split by consumer needs. Keep
raster-dependent rendering and inexpensive state assembly in consumers.

Preserve timing domain, arithmetic and precision, scan, refresh/subframe,
alpha, diagnostics and failure behavior. Timing selects the profile once;
no production consumer fallback or generated-profile lookup replaces its
send. Reuse shared math and Timing, and update the API and dependency map for
new payloads.

## Stage 4: compile and visually verify

The six applicable family rows and all 39 preset-pair assignments are
reconciled in the [Stage 4 evidence record](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#stage-4-evidence-reconciliation).
The record includes profile/mode/scan domains, static fixture sizes and
settings, package identities, runtime release/backend results, per-pair
comparison values, and retained artifacts. The current generated package is
byte-identical to the candidate package used by those checks. No affected
shader or preset inputs require a rerun.

**Stage 4 exit: met.** All applicable family rows and 39 preset-pair
assignments are reconciled to valid evidence; established tests, complete API
unit coverage, the sampler graph test, full runtime compilation and matched
legacy comparisons pass on the required backends. Comparisons use static
fixtures and central-10% mean-sRGB CIEDE2000 <= 1 on each backend. No
unresolved in-scope failures or missing evidence remain. Famicom paired graph
comparison, live captures and stronger full-image or temporal gates are out of
scope.

## Stage 5: production cutover and cleanup

### Performance review and compatibility scope

The four representative sets (RF, composite, RGB and RGB-VGA) have recorded
RetroArch and librashader timings. Retain the Stage 4 visual comparisons,
runtime compilation results and Stage 5 timings with their original package,
runtime and backend identities. The compatibility finding below leaves the
migration work and the collected evidence valid within their measured scope.
See the [automated sample results](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#automated-sample-results).

- **RetroArch stable, D3D12:** A rendering bug predates the migration and is
  isolated to this release and backend. Treat it as an existing compatibility
  issue outside the migration gate. The recorded compile and startup timings
  still describe their measured intervals.
- **RetroArch nightly, D3D12:** Rendering works in the observed configuration.
  Keep any comparisons within the same release. The stable rendering defect
  prevents a valid stable-to-nightly D3D12 comparison.
- **RetroArch, Vulkan:** The preliminary stable captures showed roughly
  1 ms of additional frame time on the candidate. Nightly showed no
  steady-state frame-time degradation in the observed comparison. Record
  both observations with their release and backend. Treat the preliminary
  stable delta as nonblocking for this migration.
- **Librashader:** The RetroArch stable D3D12 bug does not affect librashader.
  Its visual comparisons and total CLI timings remain valid. The CLI timings
  include startup, compilation, rendering and PNG output.

These findings close Step 1 for the migration. Future profiling is recommended
to optimize the contract fetch architecture, including investigation of the
branching hotspots observed on stable Vulkan. That work is outside this plan.

### Progress and next actions

Stage 3 migrated production graphs in place. Track the remaining cutover
measures in the matrix or linked evidence with revision and package identity.

| Measure | Completion target |
| --- | --- |
| Stage 4 family and preset coverage | All applicable rows reconciled and Stage 4 closed |
| Performance | Step 1 complete for the migration. Representative timings and observed release limitations are recorded. |
| Production legacy selections | Source presets select no removed legacy paths. Rebuilt full and trimmed package verification remains in Step 3. |
| Retired paths and references | Stage 5 Step 2 is closed: source removals are made, the full suite passes and the gate evidence is recorded. Final package checks remain in Step 3. Scope and evidence: [legacy removal inventory](CONTRACT_FETCH_LEGACY_REMOVAL_INVENTORY.md). |
| Final validation | Both builds, package inspection and all affected tests and compilation checks pass |

1. **Complete.** Record representative timings and review the performance and
   compatibility findings within their measured scope.
2. **Complete.** Remove obsolete legacy paths and the FrameH fallback. Retire comparison
   paths and obsolete timing transport, preserving reusable math and
   independently required behavior. The
   [legacy removal inventory](CONTRACT_FETCH_LEGACY_REMOVAL_INVENTORY.md)
   lists the removal set, the includes and symbols it orphans, generated
   outputs, and the script, tool and test impacts. Decisions D1-D15 are
   confirmed, including the 1015 width constant rename to
   CFETCH_TIMING_MIN_WIDTH. D16 is confirmed in part: SENDS is live, the
   integration matrix and baseline are historical, and four other cfetch
   records are flagged for confirmation. D17-D23 record the decisions from the
   2026-12-29 review. F1-F4 are fixed, and the six PCE checks are restored
   against the base presets. The full suite passes with Vulkan enabled (376
   tests). G1, G2, G4 and G5 evidence is recorded. The only G1 baseline
   difference is the expected version-1015 rejection. See
   the [review record](CONTRACT_FETCH_LEGACY_REMOVAL_INVENTORY.md#14-stage-5-step-2-review-2026-12-29),
   the [latest results](CONTRACT_FETCH_LEGACY_REMOVAL_INVENTORY.md#16-full-run-and-gate-corrections-2026-12-29)
   and [gate evidence](CONTRACT_FETCH_STAGE5_STEP2_GATES.json). Step 2 is closed.
   Full and trimmed package rebuild and inspection remain Step 3.
3. **Complete.** The documentation and inventory updates are made (see
   [the documentation record](CONTRACT_FETCH_LEGACY_REMOVAL_INVENTORY.md#17-step-3-documentation-2026-12-29));
   builds, package inspection, tests and compilation remain.
   Update user/contributor documentation and inventory. Rebuild full and
   trimmed packages, inspect actual contents and indirect references, then
   rerun affected tests and compilation checks. Record commands, results,
   package identities and any remaining blockers.

**Stage 5 exit:** Stage 4 is closed and Step 1 is complete under the scope
above. Both production packages use migrated shaders and contain zero obsolete
comparison or timing transport paths and references. Final full and trimmed
builds, package inspection, affected tests and compilation checks pass. Any
new migration regression must be resolved before cutover. Track the existing
stable RetroArch D3D12 rendering bug separately from these gates.
