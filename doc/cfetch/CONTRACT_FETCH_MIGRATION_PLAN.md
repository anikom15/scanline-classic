# Contract Fetch Migration Plan

## Goal and status

Expand the [PCE prototype](../PCE_TIMING_SEND_PROTOTYPE_PLAN.md) to all applicable
production shaders and presets. Fragment-only contract fetches supplement,
not replace, the contract function API. Use the current 1016
[API](CONTRACT_FETCH_API.md), not the prototype's historical 1014 layout;
1015 is compatibility-only.

Keep legacy shaders and reproducible comparison presets outside production
until visual verification **and** deferred performance evaluation are complete.
Intermediate packages selecting legacy consumers are not release-ready.
Preserve reusable calculations still needed by send producers.

**Stages 1 and 2 are complete; Stages 3-5 are open.** Stage 2 maps 36 consumers,
three producers and 14 timing-independent passes; 28 texture tests cover
41 valid profile/mode/scan pairs. These are bounded results, not full API unit
coverage or cutover evidence.

| Reference | Authority |
| --- | --- |
| [API](CONTRACT_FETCH_API.md) | Accessors, payloads, validation, precision and failures |
| [Dependency map](CONTRACT_FETCH_DEPENDENCY_MAP.md) | Exact consumer inputs, helper changes, stages, aliases and allocations |
| [Integration matrix](CONTRACT_FETCH_INTEGRATION_MATRIX.md) | Source routes, migration pairs, valid domains and test assignments |
| [Sampler test](CONTRACT_FETCH_SAMPLER_TEST.md) | Implementation instructions for the generated-preset source graph check |
| [Source inventory](CONTRACT_FETCH_INVENTORY.md) | Historical caller/package inventory and baseline ownership |
| [Send inventory](CONTRACT_FETCH_SENDS.md) | Historical prototype transport and resolved limitations |
| [Baseline evidence](CONTRACT_FETCH_BASELINE.md) | Reproduction settings, captures and measured comparisons |
| [Stage 3 evidence](CONTRACT_FETCH_MIGRATION_EVIDENCE.md) | PCE and RF troubleshooting, test commands and results |
| [Handoff discussion](CONTRACT_FETCH_MIGRATION_DISCUSSION.md) | Stage 2 evidence, accepted limits and decision rationale |

Mark progress only when exit criteria are met; record exact commands, results,
limitations and the owner of any remaining gap. Skips and expected failures are
not passes. Change source inputs, never hand-edit generated output.

Testing scope is limited to passing established tests, full compilation tests
on RetroArch and librashader with both D3D12 and Vulkan, legacy visual spot
comparisons on both D3D12 and Vulkan, and passing unit coverage for the entire
contract fetch API. Add one targeted source graph test for sampler bindings
as specified below. The legacy comparisons are the graph integration tests;
other consumer-procedure or graph-regression gates and live RetroArch captures
are out of scope.

Stage 1 completed the inventory, baselines and visual protocol. Stage 2 defined
and tested the fetch contract and implementation map; its closure evidence is
in the [handoff](CONTRACT_FETCH_MIGRATION_DISCUSSION.md). Stage 3 may add
versioned SystemSetup variants for distinct precomputations without changing
the Timing layout. No custom real-pass runner is required.

## 3. Migrate by pipeline family

Start with the dependency map and source-route matrix; no further mapping
decision is needed before implementation.

- [x] Standardize the PCE composite prototype first. Resolve FrameH fallback
  and prototype-only limitations; compare with retained consumer/professional
  baselines before broad rollout. The PCE consumers use 1016; historical
  validation is recorded in the [baseline](CONTRACT_FETCH_BASELINE.md).
- [ ] Migrate remaining system/signal/display consumers in graph order:
  sync, pixel/DSP/IQ noise, bandlimit, modulation/demodulation, clamp and filters.
- [ ] Migrate presentation, VGA and other distinct paths. Preserve scan,
  refresh/subframe behavior, alpha, bypasses, feedback, diagnostics and precision.
- [ ] For each family, update source graph definitions and run the applicable
  established tests, compilation tests and matched legacy comparisons; record
  shader/preset progress and intentional differences in the matrix.
- [ ] Add and pass one source graph test over generated presets. For every
  shader, verify each non-built-in `sampler2D` symbol is defined by a preset
  alias, a pass name (`#pragma name`), or a preset texture declaration
  (for example `BORDER`); follow the [implementation instructions](CONTRACT_FETCH_SAMPLER_TEST.md).
- [ ] Establish and pass unit test coverage for the entire contract fetch API.
  Audit the existing tests and cover any gaps without assuming the bounded
  Stage 2 evidence establishes full API coverage.

### Stage 3 progress

Progress means source implementation and graph/lifetime changes, not visual
acceptance or production cutover. Mark a row complete only after the family
exit criteria below are met and its exact evidence is recorded.

| Family | Current status | Implementation scope | Remaining evidence |
| --- | --- | --- | --- |
| PCE composite | Consumer and professional send routes pass librashader D3D12/Vulkan rendering and matched D3D12 center-spot comparisons (max CIEDE2000 0.089286) | `sys/pce-cv-send.json` and `disp/crt-cv-sd-send.json` include Timing, migrated system/display consumers, DSP clamp and standard beam setups, and presentation | Complete Vulkan legacy comparisons and remaining applicable established and compilation tests; pilot comparisons do not close Stage 4 |
| SFC/PSX/MD/Neo Geo system and signal | In progress | Non-PCE RGB/YC/YBR system graphs select Timing and migrated system nodes, including applicable component/YC-filter setups; both RGB-to-CV-to-IQ graphs select the combined setup | Complete applicable established tests, compilation tests and legacy comparisons |
| CV/YC SD display | In progress | The PCE CV send candidate selects migrated CV consumers and setup sends | Provide migrated candidate graphs for other applicable CV/YC routes; complete applicable tests and legacy comparisons |
| RGB SD/VGA display | In progress | RGB clamp setup is wired in both graphs; VGA beam setup is also wired | Migrate `display-rgb-filter` and `display-rgb-vga-filter`, which still select the profile in vertex; complete applicable tests and legacy comparisons |
| Famicom RGB/YC/TTL | In progress | System graphs select Timing and migrated sync/bandlimit nodes | Migrate `famicom-rgb`, which still selects the profile in vertex; complete applicable tests and legacy comparisons; no production preset-only gate |
| IQ/RF | In progress | CV/IQ conversion, filters and IQ noise use Timing and shared RF geometry; MD/SFC RF production renders pass 48/48 and 64/64 cases respectively across both backends | Provide a migrated PCE RF system candidate: `sys/pce-cv-iq.json` has no Timing send and still selects legacy system nodes. Complete applicable tests and matched comparisons |
| Presentation/post | In progress | FrameV, phosphor, beam and beam-vga fetch-based implementations exist; PCE CV send selects the standard chain and VGA selects beam-vga | Provide migrated presentation candidates for remaining display graphs, which still select legacy FrameV/phosphor and, for SD, beam; complete applicable tests and legacy comparisons |
| Timing-independent nodes | Complete | Color, bezel, CRT, mask, input, amplifier, limiter and PCE/sum/color nodes remain fetch-free | Preserve bindings when send insertion displaces Source; no timing-transport tests |

The PCE prototype result is a pilot, not evidence for every-family visual
equivalence or performance. File and preset progress must be recorded against
the integration matrix as implementation proceeds; planned cases do not count
as passing evidence.

See [Stage 3 evidence](CONTRACT_FETCH_MIGRATION_EVIDENCE.md) for RF and PCE
troubleshooting and bounded results. The RF production routes still use legacy
CV display nodes; renders are not matched comparisons.

Follow the [dependency map](CONTRACT_FETCH_DEPENDENCY_MAP.md) for fetch/stage
invariants and domain, alias, allocation and producer requirements.

**Exit:** all in-scope graphs use the fetch contract where required, with no
production consumer fallback or generated-profile lookup replacing its send.
Profile selection remains in the producer. Applicable established tests,
compilation tests, the sampler-binding source graph test and legacy comparisons
pass; the full contract fetch API has passing unit coverage.

## 4. Compile and visually verify

- [ ] Pass the established tests, including
  `python -m unittest discover -s tests -p "test_*.py" -v` with
  `SCANLINE_VULKAN_TESTS=1` in the documented GPU environment, and
  `python build.py --lint-shaders --strict-structure`. Resolve failures and skips.
- [ ] Audit unit coverage for every contract fetch API entry point, add missing
  unit tests, and ensure the complete API unit suite passes.
- [ ] Run the full established standalone shader and preset compilation tests
  for both RetroArch and librashader on D3D12 and Vulkan. For RetroArch, cover
  supported stable and nightly configurations. Record outcomes separately for
  each runtime, backend and applicable release; an XFAIL or skipped case is not
  a pass.
- [ ] Create a Stage 4 evidence row for each migrated family. Include:
  migrated revision; presets and source routes; valid profile/mode/scan pairs;
  representative settings and static fixture dimensions; RetroArch and
  librashader compilation results on both backends; applicable established test
  results; paired PNG run directories for both backends; and the owner of any
  exception.
- [ ] Compare matched legacy/migrated librashader PNGs for all applicable valid
  modes in the agreed matrix using the
  [existing harness](../LIBRASHADER_COMPATIBILITY_TESTING.md) on both D3D12 and
  Vulkan. Require central-10% mean-sRGB CIEDE2000 <= 1; retain settings, images,
  values and explicit dispositions for differences.

**Exit:** established tests and unit tests covering the entire contract fetch
API pass. The full RetroArch and librashader compilation tests pass on D3D12 and
Vulkan, the sampler-binding source graph test passes, and accepted legacy spot
comparisons pass on both backends at CIEDE2000 <= 1. Live RetroArch captures,
stronger full-image/temporal comparisons, other graph-regression suites and a
new runner are out of scope. Exceptions need dispositions and do not close
Stage 4.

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
required before final cutover and comparison cleanup. Follow the
[evaluation and disposition requirements](CONTRACT_FETCH_MIGRATION_DISCUSSION.md#deferred-performance-evaluation).

**Exit:** no production package ships/selects legacy shaders; all supported
families have migration evidence, retained comparisons are retired after both
evaluations, and the final build and relevant checks pass.
