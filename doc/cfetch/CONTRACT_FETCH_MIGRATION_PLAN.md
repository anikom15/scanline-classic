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
  transport. Stage 3 may add versioned SystemSetup producer variants when a
  pipeline needs a distinct precomputation without changing Timing layout.
- [x] Specify producer order/lifetime, reads, validation, image aliases,
  allocation/scaling and feedback preservation.
- [x] Prove bounded producer/accessor behavior with existing Vulkan tests and
  independent profile-derived references across the valid catalog domain.

**Exit met:** the API and active Stage 3 implementation map are complete.
No custom real-pass runner or exhaustive new case inventory is required.

## 3. Migrate by pipeline family

Start with the dependency map and source-route matrix; no further mapping
decision is needed before implementation.

- [x] Standardize the PCE composite prototype first. Resolve FrameH fallback
  and prototype-only limitations; compare with retained consumer/professional
  baselines before broad rollout.
  **Exit met:** PCE system and display consumers use the 1016 contract-fetch
  API; retained legacy nodes remain as comparison baselines. Verified with
  `python scripts/lint_shaders.py --strict-structure`,
  `python build.py --lint-shaders --strict-structure`, and
  `SCANLINE_VULKAN_TESTS=1 python -m unittest discover -s tests -p "test_*.py" -v`
  (289 tests passed). The PCE `pceav-send`/`pceav` librashader pair passed all
  six line262/line263 size/mode cases on Vulkan and D3D12; all matched
  CIEDE2000 comparisons were <= 0.003549.
- [ ] Migrate remaining system/signal/display consumers in graph order:
  sync, pixel/DSP/IQ noise, bandlimit, modulation/demodulation, clamp and filters.
- [ ] Migrate presentation, VGA and other distinct paths. Preserve scan,
  refresh/subframe behavior, alpha, bypasses, feedback, diagnostics and precision.
- [ ] For each family, update source graph definitions and add focused Vulkan
  regressions for changed production procedures. Assert discrete decisions and
  boundary-sensitive quantities against independent references. Rerun existing
  librashader compilation/rendering and matched baseline comparisons; record
  shader/preset progress and intentional differences in the matrix.

### Stage 3 progress

Progress means source implementation and graph/lifetime changes, not visual
acceptance or production cutover. Mark a row complete only after the family
exit criteria below are met and its exact evidence is recorded.

| Family | Current status | Implementation scope | Remaining evidence |
| --- | --- | --- | --- |
| PCE composite | Consumer and professional send routes pass librashader D3D12/Vulkan rendering and matched D3D12 center-spot comparisons (max CIEDE2000 0.089286) | System/send, PCE bandlimit/pixel, CV display/setup, clamps, FrameV/beam/post and retained legacy pairs | Complete family-focused GPU regressions and remaining Stage 4 evidence; pilot comparisons do not close Stage 4 |
| SFC/PSX/MD/Neo Geo system and signal | In progress | Sync/DAC, noise, bandlimit, YC/YBR modulation, pixel, IQ/RF and source-relative aliases; selected component- and YC-filter precompute sends | Complete graph review and focused discrete/boundary regressions for each applicable consumer route |
| CV/YC SD display | In progress | CV/YC setup, DSP clamp setup send, demodulation, sharpen/amplification and YBR filtering | Complete clamp output/boundary regressions and compile/render representative CV/YC graphs |
| RGB SD/VGA display | In progress | Native/DSP RGB filters, native RGB clamp setup, requested VGA geometry and beam/beam-vga setup paths | Complete allocation/sampler review and direct same-GPU RGB/VGA fit boundaries |
| Famicom RGB/YC/TTL | In progress | Famicom gate, noise trace/bandlimit/pixel, YBR/YC routes and test-only graph construction | Add graph regressions and representative test-only librashader cases; no production preset-only gate |
| IQ/RF | In progress | CV/RF/IQ transitions, IQ filtering/noise and display CV/IQ domain transitions | Complete packed-length/allocation boundary cases and representative RF/IQ route renders |
| Presentation/post | In progress | FrameV, phosphor, beam/beam-vga, feedback lifetimes and alpha/bypass behavior; rate-specific `DisplayBeamSetup` sends transport standard and VGA beam frame state | Complete field/subframe, feedback alias and presentation fit regressions |
| Timing-independent nodes | Complete | Color, bezel, CRT, mask, input, amplifier, limiter and PCE/sum/color nodes remain fetch-free | Preserve bindings when send insertion displaces Source; no timing-transport tests |

The PCE prototype result is a pilot, not evidence for every-family visual
equivalence or performance. File and preset progress must be recorded against
the integration matrix as implementation proceeds; planned cases do not count
as passing evidence.

**Incremental IQ/RF implementation (not family exit):** `display-cv-rf-iq` and
`display-iq-filter` now fetch CV working length from `Timing` in fragment and
derive packed geometry with `rf_frame_from_cv_length`. The independent
`rf_filter_design` remains vertex-precomputed. The existing GPU
`test_iq_geometry_from_timing_texture` passed, but checks the shared geometry
procedure rather than consumer output. Standalone SFC presets for both shaders
compiled 2/2 on each of stable/nightly Vulkan and stable/nightly D3D12 through
`tests/harness/compile-retroarch.py`; this is not production-route render
evidence. Full GPU-enabled unittest discovery passed (303 tests), as did
`python build.py --lint-shaders --strict-structure`.

The earlier standalone librashader attempt could not launch and did not have
the documented MSYS2 runtime paths set. With those paths set, production
MD and SFC RF routes executed on D3D12 and Vulkan, but every case failed the
center-luminance check; see the integration matrix for commands and logs. The
cause of the dark outputs remains uninvestigated. Consumer-output regressions,
packed-length/allocation boundaries, successful route renders and matched
baseline comparisons remain open; no Stage 3 or Stage 4 gate is closed by this
incremental work.

Implementation invariants:

- Fetches are independent and fragment-only, including through helpers.
  Keep fetch-independent state in vertex where practical and discrete varyings
  flat. Fetch-dependent state precedes rendering; fast exits may precede fetches.
- Do not move a vertex-only precomputation into a full-resolution fragment
  loop. Transport shared derived state in a compact send texture, and select a
  producer that computes only the records consumed by that pipeline. Split
  setup producers when consumers need different precomputations. This applies
  to clamp, beam, and presentation state as well as filter designs.
- Reuse fetched records where practical; prefer repeated fetches over costly
  computation/branching solely to avoid them. Trust stable-helper preconditions
  instead of repeatedly validating; validate external state at its boundary.
- Preserve native/DSP/IQ/VGA domains, active-left tracking and clamp guards.
  Restore both displaced image samplers and source-relative allocations.
  Do not add sends solely for uniformity. A single-consumer send is warranted
  when it replaces expensive work otherwise repeated for every fragment.

**Exit:** all in-scope graphs use the fetch contract where required, with no
production consumer fallback or generated-profile lookup replacing its send.
Profile selection remains in the producer; focused family regressions pass.

## 4. Compile and visually verify

- [ ] Run a family-focused implementation gate before broad verification:
  add the minimum changed-procedure Vulkan regressions, run the exact focused
  command, and record revision, result, skipped/failed cases and limitations.
- [ ] Run focused tests during migration, then
  `python -m unittest discover -s tests -p "test_*.py" -v` with
  `SCANLINE_VULKAN_TESTS=1` in the documented GPU environment, and
  `python build.py --lint-shaders --strict-structure`. Resolve failures and skips.
- [ ] Exercise affected standalone shaders/preset matrices with the existing
  compilation harness on supported stable/nightly Vulkan and Windows D3D12
  configurations. Use existing librashader compilation/rendering for supported
  production graphs. Record stable/nightly Vulkan and D3D12 outcomes separately;
  an XFAIL or skipped case is not a pass.
- [ ] Create a Stage 4 evidence row for each migrated family. Include:
  migrated revision; presets and source routes; valid profile/mode/scan pairs;
  representative settings and static fixture dimensions; stable/nightly Vulkan
  compilation; Windows D3D12 compilation and rendering; focused behavioral
  regressions; paired PNG run directories; and the owner of any exception.
- [ ] Compare matched legacy/migrated librashader PNGs for all applicable valid
  modes in
  the agreed matrix using the [existing harness](../LIBRASHADER_COMPATIBILITY_TESTING.md).
  Require central-10% mean-sRGB CIEDE2000 <= 1; retain settings, images, values
  and explicit dispositions for differences.

**Exit:** for every in-scope family, source routes compile in supported stable/
nightly Vulkan and Windows D3D12 configurations, migrated librashader graphs
render successfully, and accepted paired comparisons meet CIEDE2000 <= 1.
Complementary Vulkan behavioral regressions pass. D3D12 needs compilation and
visual checks, not Vulkan-only tests. Live RetroArch captures, stronger
full-image/temporal comparisons and a new runner are not required. Exceptions
need dispositions and do not close Stage 4.

## 5. Production cutover and cleanup

- [ ] Remove production legacy selections and FrameH consumer fallback only
  after the source family has met the Stage 4 exit and deferred performance
  policy.
  Rebuild full/trimmed packages and verify actual contents and indirect
  references, not only source names; legacy comparisons remain outside packages.
- [ ] After visual verification and deferred performance evaluation, remove
  retained comparison paths and obsolete `timing-send-read.inc`,
  `timing-send.inc` and `timing_send_*` transport. Preserve needed shared math.
- [ ] Update user/contributor documentation and inventory; rebuild and rerun
  affected tests, package and compilation checks. Record final results.

Performance comparison is deferred, not a Stage 3 or Stage 4 gate, but is
required before final cutover and comparison cleanup. Define and record:

- representative production graphs and one or more stable system presets;
- cold versus warm cache state, with the cache environment cleared consistently;
- unchanged clock, resolution, backend, driver, preset settings and input fixture;
- compile-time benchmarks when automation is available, and frame-time
  benchmarks when a supported harness can measure steady-state rendering;
- enough repeated samples to report median and spread, plus environment,
  cache, GPU, driver, revision and startup-inclusive versus steady-state timing;
- no pass/fail threshold from startup or compile-marker timings alone.

A performance result is acceptable for cutover only when it has a disposition:
no meaningful regression, a measured bounded regression accepted as intentional,
or a blocking regression with a named owner and follow-up. The existing harness
cannot automate frame-time comparison. Preliminary PCE observations are not
all-family evidence and do not settle later graphs.

**Exit:** no production package ships/selects legacy shaders; all supported
families have migration evidence, retained comparisons are retired after both
evaluations, and the final build and relevant checks pass.
