# Contract Fetch Migration Plan

## Status and scope

Stages 1, 2 and 3 are closed. Applicable production graphs use fragment-only
contract fetches with the current 1016 [API](CONTRACT_FETCH_API.md); 1015 is
compatibility-only. Fetch supplements the contract function API. Production
presets migrate in place; historical packages provide the legacy comparison.

Stage 4 is **open** for evidence reconciliation and visual verification;
Stage 5 is **open** for performance disposition, cutover and cleanup. Existing
passing results are inputs to Stage 4, not an automatic declaration of its
closure. No user decision is currently blocking the remaining work.

Start with the [Stage 3 closure and rerun guide](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#stage-3-closure-and-rerun-guide),
the [route and domain matrix](CONTRACT_FETCH_INTEGRATION_MATRIX.md), and the
[dependency map](CONTRACT_FETCH_DEPENDENCY_MAP.md). The
[discussion](CONTRACT_FETCH_MIGRATION_DISCUSSION.md) retains historical
rationale and the [performance policy](CONTRACT_FETCH_MIGRATION_DISCUSSION.md#deferred-performance-evaluation);
the [baseline](CONTRACT_FETCH_BASELINE.md) records comparison provenance.

Keep comparison paths outside production until visual verification and
deferred performance evaluation are complete. Intermediate packages selecting
legacy consumers are not release-ready. Change source inputs, not generated
`out/` or `out-trim/` files.

### Evidence reuse

The final Stage 3 package at worktree revision `9d6d0d6` contains 401 files and
has package-tree SHA-256
`6074216902d8e8e990a499c8d48983204ec1ade4d698f052c926da4734a2f703`.
Its [gate record](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#final-stage-3-gate-current-candidate-snapshot)
reports 372 tests with one platform-only skip, 252 RetroArch compilation cases,
and 39 matched preset pairs (805 cases on each of D3D12 and Vulkan). The API
inventory covers 80 functions and the generated-preset sampler graph test
passed. The record distinguishes subsequent test-only changes and focused
follow-up; do not attribute an earlier test run to those changes.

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
outputs; `Source` remains the preceding image input. Migrated routes use
`frameh-fetch.slang`, with `FrameH` reading the image via `Original`; legacy
routes use `frameh.slang` only for comparison.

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

### Progress and next actions

| Measure | Available evidence | Remaining work |
| --- | --- | --- |
| Matched production presets | 39/39 pairs passed on each backend in the final Stage 3 snapshot | Reconcile all 39 route rows and their settings, artifacts and current applicability |
| Runtime compilation | 252 selected RetroArch cases passed across stable/nightly and D3D12/Vulkan; matched librashader cases rendered on both backends | Reconcile runtime/backend/release coverage for each applicable route |
| Unit and graph checks | 80 API functions inventoried; established suite and sampler graph test passed on the recorded snapshot | Verify applicability to the candidate, including subsequent test-only changes |
| Famicom | Standalone shader evidence only; no production input selects a Famicom graph | Record the exclusion; do not create a production graph or claim paired coverage |

1. Identify the candidate source revision, package hash and reference package.
   Review the final gate record, route matrix and valid `output_modes`; apply
   the evidence-reuse rule before deciding what needs a rerun.
2. Record a verification row for every migrated family, cross-referencing all
   39 applicable preset pairs. Include routes/presets, valid profile/mode/scan,
   fixture dimensions, settings and formats, test and runtime/backend/release
   results, comparison values, artifacts and evidence identities. Record
   Famicom separately as the stated scope exception.
3. Rerun only affected or missing checks using the
   [rerun guide](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#stage-3-closure-and-rerun-guide).
   Resolve failures, skips, XFAILs and missing evidence instead of counting
   them as passes. Record exact commands, results and any outstanding owner.
4. Count reconciled rows and exceptions in the matrix or linked evidence.
   Mark Stage 4 closed only after the exit below is met; keep performance
   separate from this stage.

**Stage 4 exit:** all applicable family rows and 39 preset-pair assignments are
reconciled to valid evidence; established tests, complete API unit coverage,
the sampler graph test, full runtime compilation and matched legacy
comparisons pass on the required backends. Comparisons use static fixtures
and central-10% mean-sRGB CIEDE2000 <= 1 on each backend. No unresolved
in-scope failures or missing evidence remain. Famicom paired graph comparison,
live captures and stronger full-image or temporal gates are out of scope.

## Stage 5: production cutover and cleanup

### Progress and next actions

Stage 3 migrated production graphs in place; it did not authorize removal of
comparison paths or establish all-family performance. Track the following
measures in the matrix or linked evidence, with revision and package identity:

| Measure | Completion target |
| --- | --- |
| Stage 4 family and preset coverage | All applicable rows reconciled and Stage 4 closed |
| Performance | Every selected representative graph has an explicit nonblocking disposition under the deferred policy |
| Production legacy selections | Zero in both rebuilt full and trimmed packages |
| Retired paths and references | Zero obsolete comparison or timing-transport paths and indirect references in the final packages |
| Final validation | Both builds, package inspection and all affected tests and compilation checks pass |

1. Select and record representative production graphs and stable system
   presets for performance evaluation. Follow the
   [deferred policy](CONTRACT_FETCH_MIGRATION_DISCUSSION.md#deferred-performance-evaluation):
   control cache and environment, use repeated samples, distinguish compile
   from steady-state frame time, and record median, spread and provenance.
   Benchmark compile time when automation is available. Perform frame-time
   analysis manually; manual analysis is sufficient and automated frame-time
   tooling is not required. Record the method and results; startup-inclusive
   timing is not frame time. Record unavailable measurements and their
   disposition explicitly; do not invent a threshold or treat preliminary PCE
   results as all-family evidence. A blocking regression needs an owner and
   follow-up and prevents cutover; acceptance of a bounded regression must be
   recorded.
2. After each family's Stage 4 and performance requirements are satisfied,
   remove obsolete legacy paths and the FrameH fallback. After visual and
   performance evaluation, retire comparison paths and obsolete timing
   transport, preserving reusable math and independently required behavior.
3. Update user/contributor documentation and inventory. Rebuild full and
   trimmed packages, inspect actual contents and indirect references, then
   rerun affected tests and compilation checks. Record commands, results,
   package identities and any remaining blockers.

**Stage 5 exit:** Stage 4 is closed; representative performance results and
unavailable measurements have nonblocking recorded dispositions; no
production package selects legacy shaders or retains obsolete comparison or
timing transport paths and references; final full and trimmed builds, package
inspection and relevant tests and compilation checks pass. No unresolved
blocking regression, failure or missing required evidence remains.
