# Contract Fetch Migration Plan

## Goal and scope

Expand the [PCE prototype](../PCE_TIMING_SEND_PROTOTYPE_PLAN.md) to all applicable
production shaders and presets. Fragment-only contract fetches supplement,
not replace, the contract function API. Use the current 1016
[API](CONTRACT_FETCH_API.md), not the prototype's historical 1014 layout;
1015 is compatibility-only.

Keep legacy shaders and reproducible comparison presets outside production
until visual verification **and** deferred performance evaluation are complete.
Intermediate packages selecting legacy consumers are not release-ready.
Preserve reusable calculations still needed by send producers.

## Status and reference ownership

**Stages 1 and 2 are complete; Stages 3-5 are open.** Stage 2 maps 36 consumers,
three producers and 14 timing-independent passes; 28 texture tests cover
41 valid profile/mode/scan pairs. These are bounded results, not cutover evidence.

| Reference | Authority |
| --- | --- |
| [API](CONTRACT_FETCH_API.md) | Accessors, payloads, validation, precision and failures |
| [Dependency map](CONTRACT_FETCH_DEPENDENCY_MAP.md) | Exact consumer inputs, helper changes, stages, aliases and allocations |
| [Integration matrix](CONTRACT_FETCH_INTEGRATION_MATRIX.md) | Source routes, migration pairs, valid domains and test assignments |
| [Source inventory](CONTRACT_FETCH_INVENTORY.md) | Historical caller/package inventory and baseline ownership |
| [Send inventory](CONTRACT_FETCH_SENDS.md) | Historical prototype transport and resolved limitations |
| [Baseline evidence](CONTRACT_FETCH_BASELINE.md) | Reproduction settings, captures and measured comparisons |
| [Handoff discussion](CONTRACT_FETCH_MIGRATION_DISCUSSION.md) | Stage 2 evidence, accepted limits and decision rationale |

Mark progress only when exit criteria are met; record exact commands, results,
limitations and the owner of any remaining gap. Skips and expected failures are
not passes. Change source inputs, never hand-edit generated output.

## 1. Inventory and baseline — complete (4/4)

- [x] Map legacy shaders, FrameH fallback, other profile readers, callers,
  preset families and full/trimmed packages; identify timing-independent passes.
- [x] Record sends, layouts, dependencies, supported domains and prototype gaps.
- [x] Preserve reproducible source baselines and existing legacy outputs,
  including consumer/professional PCE references and other family routes.
- [x] Define the comparison matrix and central-10% mean-sRGB CIEDE2000 <= 1
  protocol; use existing [precision acceptance](../p64/PSEUDO64_ACCEPTANCE.md).

**Exit met:** every affected path has a migration owner, source baseline and
planned validation case. Family-specific migrated comparisons belong to Stage 4.

## 2. Define and prove the fetch contract — complete (5/5)

- [x] Specify ownership, accessors, layouts, versions, domains, precision,
  coordinate units, preconditions and explicit invalid-data behavior.
- [x] Map independent fetches, pure helpers and vertex/fragment dependencies.
- [x] Generalize Timing/setup payloads for active consumers, including exception
  transport; no further layout is required by the completed map.
- [x] Specify producer order/lifetime, reads, validation, image aliases,
  allocation/scaling and feedback preservation.
- [x] Prove bounded producer/accessor behavior with existing Vulkan tests and
  independent profile-derived references across the valid catalog domain.

**Exit met:** the API and active Stage 3 implementation map are complete.
No custom real-pass runner or exhaustive new case inventory is required.

## 3. Migrate by pipeline family

Start with the dependency map and source-route matrix; no further mapping
decision is needed before implementation.

- [ ] Standardize the PCE composite prototype first. Resolve FrameH fallback
  and prototype-only limitations; compare with retained consumer/professional
  baselines before broad rollout.
- [ ] Migrate remaining system/signal/display consumers in graph order:
  sync, pixel/DSP/IQ noise, bandlimit, modulation/demodulation, clamp and filters.
- [ ] Migrate presentation, VGA and other distinct paths. Preserve scan,
  refresh/subframe behavior, alpha, bypasses, feedback, diagnostics and precision.
- [ ] For each family, update source graph definitions and add focused Vulkan
  regressions for changed production procedures. Assert discrete decisions and
  boundary-sensitive quantities against independent references. Rerun existing
  librashader compilation/rendering and matched baseline comparisons; record
  shader/preset progress and intentional differences in the matrix.

Implementation invariants:

- Fetches are independent and fragment-only, including through helpers.
  Keep fetch-independent state in vertex where practical and discrete varyings
  flat. Fetch-dependent state precedes rendering; fast exits may precede fetches.
- Reuse fetched records where practical; prefer repeated fetches over costly
  computation/branching solely to avoid them. Trust stable-helper preconditions
  instead of repeatedly validating; validate external state at its boundary.
- Preserve native/DSP/IQ/VGA domains, active-left tracking and clamp guards.
  Restore both displaced image samplers and source-relative allocations.
  Do not add sends to timing-independent or single-use work for uniformity.

**Exit:** all in-scope graphs use the fetch contract where required, with no
production consumer fallback or generated-profile lookup replacing its send.
Profile selection remains in the producer; focused family regressions pass.

## 4. Compile and visually verify

- [ ] Run focused tests during migration, then
  `python -m unittest discover -s tests -p "test_*.py" -v` with
  `SCANLINE_VULKAN_TESTS=1` in the documented GPU environment, and
  `python build.py --lint-shaders --strict-structure`. Resolve failures and skips.
- [ ] Exercise affected standalone shaders/preset matrices with the existing
  compilation harness on supported stable/nightly Vulkan and Windows D3D12
  configurations. Use existing librashader compilation/rendering for supported
  production graphs; results must cover the migrated revision.
- [ ] Compare matched legacy/migrated librashader PNGs for all valid modes in
  the agreed matrix using the [existing harness](../LIBRASHADER_COMPATIBILITY_TESTING.md).
  Require central-10% mean-sRGB CIEDE2000 <= 1; retain settings, images, values
  and explicit dispositions for differences.

**Exit:** existing librashader compilation/rendering plus accepted baseline
comparisons suffice for production-graph migration checks; complementary
Vulkan behavioral regressions pass. D3D12 needs compilation and visual checks,
not Vulkan-only tests. Live RetroArch captures, stronger full-image/temporal
comparisons and a new runner are not required. Exceptions need dispositions.

## 5. Production cutover and cleanup

- [ ] Remove production legacy selections and FrameH consumer fallback.
  Rebuild full/trimmed packages and verify actual contents and indirect
  references, not only source names; legacy comparisons remain outside packages.
- [ ] After visual verification and deferred performance evaluation, remove
  retained comparison paths and obsolete `timing-send-read.inc`,
  `timing-send.inc` and `timing_send_*` transport. Preserve needed shared math.
- [ ] Update user/contributor documentation and inventory; rebuild and rerun
  affected tests, package and compilation checks. Record final results.

Performance comparison is deferred, not a Stage 3/4 gate. Automate compile-time
benchmarks when evaluated; the existing harness cannot automate frame-time
comparison. Record cache/environment/sample conditions separately from startup
timings; preliminary PCE observations are not all-family evidence.

**Exit:** no production package ships/selects legacy shaders; all supported
families have migration evidence, retained comparisons are retired after both
evaluations, and the final build and relevant checks pass.
