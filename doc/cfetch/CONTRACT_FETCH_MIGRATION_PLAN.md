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
versioned compact setup sends or variants for distinct precomputations without
changing the Timing layout. No custom real-pass runner is required.

## Computation placement requirements

Contract fetches are fragment-only, but moving a profile lookup to a fragment
does not justify moving its entire former vertex calculation into a
full-resolution consumer. Apply these requirements to every migrated family:

### Send pipeline placement contract

- Preset definitions list every send pipeline before `FrameH`. Send pipelines
  live under `presetdata/pipelines/send/` and may be split by domain, such as
  `send/sys` and `send/disp`, or organized by another useful domain. The send
  pipelines form a pre-`FrameH` sideband phase; consumers later fetch their
  named outputs. They need not be adjacent to their consumers.
- Order send pipelines by data dependencies: produce `Timing` before any send
  that fetches it. Keep all send pipelines before `FrameH`, regardless of
  which later system, signal, display or presentation consumer uses the data.
- Treat `Source` as image input, never as a convenient metadata channel for a
  setup payload. `FrameH` reads the original image from `Original`; send
  outputs remain named sideband data and must not replace the image source.
- A send that needs image-derived dimensions or other image state must receive
  that state through an explicit contract appropriate to the eventual
  consumer. Do not infer it from the previous send's `Source` or `SourceSize`.
  Resolve such producer/API gaps as part of migration.

### Precomputation and consumer placement

- Keep computations that need neither texture reads nor per-fragment data in
  the vertex stage when practical. Preserve reusable contract functions.
- Put shared or otherwise reusable precomputations that depend on fetched data
  in a compact setup send; a send may serve one consumer when it avoids
  repeating substantial work for every output texel. Select or split producer
  variants according to the work actually consumed by each graph.
- Fetch and validate the setup in the consumer fragment, then perform only
  raster-dependent rendering and inexpensive state assembly there. In
  particular, do not repeat filter design, tap selection, coefficient or gain
  calculation, or other former per-vertex precomputation per output texel.
- Preserve the image pipeline's signal, image sizes, source-relative
  allocations, pass order, feedback and bypasses. Reuse the preset's `Timing`
  send; do not introduce another profile selection merely to supply a
  downstream domain.
- Keep the selected timing domain, arithmetic and precision, payload
  validation and failure diagnostics intact. A setup producer must compute
  only values used by its graph, and its payload must be versioned and
  validated.

The dependency map's consumer and graph descriptions are implementation
guidance, not permission to violate these placement requirements. Update the
map and API documentation as part of implementing any new setup payload.
Lint or package generation alone does not establish correct placement,
compilation, graph bindings, or visual equivalence.

The current inline-send prototype layouts are transitional, not the target
architecture. Stage 3 must move their send passes into pre-`FrameH` send
pipelines and preserve their named data bindings. In particular, audit
producers that currently read `SourceSize` for geometry: their input must be
made explicit without using a neighboring sideband send as an image.

## 3. Migrate by pipeline family

Start with the dependency map and source-route matrix, applying the computation
placement requirements above. Resolve any producer and graph details needed to
honor them before counting a consumer as migrated.

- [x] Standardize the PCE composite prototype first. Resolve FrameH fallback
  and prototype-only limitations; compare with retained consumer/professional
  baselines before broad rollout. The PCE consumers use 1016; historical
  validation is recorded in the [baseline](CONTRACT_FETCH_BASELINE.md).
- [x] Establish the pre-`FrameH` send-pipeline layout under
  `presetdata/pipelines/send/`; allow domain-specific send pipelines, order
  them by their data dependencies, and migrate the current inline send passes.
- [ ] Migrate remaining system/signal/display consumers in graph order:
  sync, pixel/DSP/IQ noise, bandlimit, modulation/demodulation, clamp and filters.
- [ ] Audit migrated consumers for precomputations moved from vertex to a
  full-resolution fragment; move texture-dependent or shared precomputations
  into appropriately scoped compact setup sends, and retain eligible
  texture-independent work in vertex. Record corrections and graph bindings in
  the dependency map and integration matrix.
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
| PCE composite | Consumer and professional send routes pass librashader D3D12/Vulkan rendering and matched D3D12 center-spot comparisons (max CIEDE2000 0.089286) | `send/sys/timing.json`, `send/sys/rgb.json`, and `send/disp/cv-sd.json` provide the pre-`FrameH` sidebands; `sys/pce-cv-send.json` and `disp/crt-cv-sd-send.json` retain image passes | Complete Vulkan legacy comparisons and remaining applicable established and compilation tests; pilot comparisons do not close Stage 4 |
| SFC/PSX/MD/Neo Geo system and signal | In progress | Non-PCE RGB/YC/YBR system graphs select Timing and migrated system nodes, including applicable component/YC-filter setups; both RGB-to-CV-to-IQ graphs select the combined setup | Complete applicable established tests, compilation tests and legacy comparisons |
| CV/YC SD display | In progress | The PCE CV send candidate selects migrated CV consumers and setup sends | Provide migrated candidate graphs for other applicable CV/YC routes; complete applicable tests and legacy comparisons |
| RGB SD/VGA display | In progress | RGB clamp/filter setup producers and consumers are implemented in `send/disp/rgb-sd.json` and `send/disp/rgb-vga.json`, before `FrameH`; shared raster helpers live in `display-raster-timing.inc`, included by RGB and YBR | Preserve `RGBFilterInput`; finish backend graph compilation, resolve the VGA feedback semantic failure, applicable tests and legacy comparisons |
| Famicom RGB/YC/TTL | In progress | System graphs select Timing and migrated sync/bandlimit nodes; `famicom-rgb` has an unverified fetch-based draft | Verify and correct the draft against the fetch and placement requirements, then complete applicable tests and legacy comparisons; no production preset-only gate |
| IQ/RF | In progress | CV/IQ conversion, filters and IQ noise use Timing and shared RF geometry; MD/SFC RF production renders pass 48/48 and 64/64 cases respectively across both backends | Provide a migrated PCE RF system candidate: `sys/pce-cv-iq.json` has no Timing send and still selects legacy system nodes. Complete applicable tests and matched comparisons |
| Presentation/post | In progress | FrameV, phosphor, beam and beam-vga fetch-based implementations exist; PCE CV send selects the standard chain and VGA selects beam-vga | Provide migrated presentation candidates for remaining display graphs, which still select legacy FrameV/phosphor and, for SD, beam; complete applicable tests and legacy comparisons |
| Timing-independent nodes | Complete | Color, bezel, CRT, mask, input, amplifier, limiter and PCE/sum/color nodes remain fetch-free | Preserve bindings when send insertion displaces Source; no timing-transport tests |

The PCE prototype result is a pilot, not evidence for every-family visual
equivalence or performance. File and preset progress must be recorded against
the integration matrix as implementation proceeds; planned cases do not count
as passing evidence.

**Stage 3 implementation progress (2026-12-28)**
- [x] Pre-`FrameH` send layout: added granular system and display send
  pipelines, moved the current inline sends out of image pipelines, and updated
  37 input presets to list only their required sends before the system pipeline
  containing `FrameH`. Migrated routes use the separate `frameh-fetch.slang`
  and fetch `Timing` by name/`TimingSize`; legacy routes retain the independent
  `frameh.slang`. Beam setup producers now read the future image allocation
  through `BeamInputSize`, not the preceding send's `SourceSize`. System
  bandlimit consumers now use `Source`/`SourceSize` for their adjacent image
  inputs, with obsolete `SystemInput`/`Sum` sampler dependencies removed; a
  graph regression test checks their source-stage adjacency and dependencies.
- Validation:
  - `python build.py --lint-shaders --strict-structure` passed (245 shader
    files; package generation completed).
  - `.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_shader_compilation_presets.py -v`
    passed (11 tests).
  - `$env:SCANLINE_VULKAN_TESTS='1'; .\.venv\Scripts\python.exe -m unittest discover -s tests -p test_vulkan_timing_texture.py -v`
    passed (37 tests).
  - `$env:SCANLINE_VULKAN_TESTS='1'; .\.venv\Scripts\python.exe -m unittest discover -s tests -p test_contract_fetch_api.py -v`
    passed (4 tests).
  - `$env:SCANLINE_VULKAN_TESTS='1'; .\.venv\Scripts\python.exe -m unittest discover -s tests -p test_vulkan_pseudo64_consumers.py -k test_preset_presentation_full_filter -v`
    passed (1 test); the same command with
    `-k test_send_preset_presentation_full_filter` passed (1 test).
  - `.\.venv\Scripts\python.exe scripts\lint_py.py` passed (60 files).
  `test_shader_compilation_presets.py` needs the project virtual environment:
  the global Python lacks `jsonschema`.
- Targeted `consumer/md-rgb.slangp` compilation/rendering on librashader D3D12
  and Vulkan was attempted with
  `.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --librashader-cli .\external\librashader\target\release\librashader-cli.exe --system md --preset consumer/md-rgb.slangp --driver d3d12 --driver vulkan --timings`.
  All 48 cases stopped before rendering: the CLI exited with
  `3221225781` (`0xC0000135`, DLL not found) and emitted no output. This is an
  environment/tool-runtime blocker, not shader compilation evidence.
- Remaining: full RetroArch/librashader backend compilation and matched
  legacy comparisons are still required. The known VGA feedback semantic
  failure is unresolved; this send-layout change does not establish a cause
  or a visual-comparison result.
- [ ] RGB SD/VGA display: added versioned SD/VGA compact setup producers for
  the Kaiser design and changed both filters to fetch that design rather than
  recompute it per output pixel. The current draft inserts the selected setup
  after clamp; this is transitional and must move to a pre-FrameH display send
  pipeline. The consumer must continue reading the clamped image and its size
  through `RGBFilterInput`, while reusing the preset's Timing send.
  `consumer/md-rgb.slangp` compiles 4/4 on
  stable/nightly Vulkan and D3D12. Standalone filter/setup shaders also compile
  4/4 on each target. The VGA full preset graph fails on all four targets:
  `Phosphor3Feedback` is missing after the phosphor pass is aliased as
  `BeamInput`; resolve how the graph exposes both feedback and beam image
  bindings before treating the VGA graph as complete. No matched comparisons
  have been produced. Extracted the shared raster output-length, max-line and
  presentation-fit helpers from the YBR-named include to
  `display-raster-timing.inc`; both RGB and YBR include the neutral header.
- [ ] Famicom RGB/YC/TTL: source implementation started for `famicom-rgb`;
  it now fetches Timing records in the fragment instead of selecting a profile
  in the vertex. This draft is unverified; audit its correctness and placement
  before counting it as migrated. Family exit remains open, and Famicom
  graph-only coverage is still limited by the accepted matrix exclusions.
- Verification so far: `python build.py --lint-shaders --strict-structure`
  passed; strict lint checked 244 shader files and package generation
  completed. `python -m unittest discover -s tests -p
  test_shader_compilation_presets.py -v` passed (11 tests). With
  `SCANLINE_VULKAN_TESTS=1`, `python -m unittest discover -s tests -p
  test_contract_fetch_api.py -v` passed (4 tests, including the SD/VGA setup
  API). The full Python discovery command is currently
  blocked by missing `jsonschema` and `matplotlib`; it reported two import
  errors and 162 skipped tests. `python build.py --lint-shaders --strict-structure` passed
  and generated the package presets; `python scripts/lint_py.py` passed for
  60 Python files. From `tests/`, `python -m unittest test_contract_fetch_api -v`
  reported `OK (skipped=3)` without Vulkan tests; skips are not passes.
  After the shared raster-header refactor, `python scripts/lint_shaders.py
  --strict-structure` passed (244 files), `python scripts/lint_py.py` passed
  (60 files), `.\.venv\Scripts\python.exe -m unittest discover -s tests -p
  test_shader_compilation_presets.py -v` passed (11 tests), and with
  `SCANLINE_VULKAN_TESTS=1`,
  `python -m unittest discover -s tests -p
  test_vulkan_pseudo64_consumers.py -k test_send_output_length -v` passed
  (2 focused Vulkan tests). The RGB/YBR presentation-filter comparison passed
  with `python -m unittest discover -s tests -p
  test_vulkan_pseudo64_consumers.py -k test_preset_presentation_full_filter
  -v` (1 test), and the shipped YBR send-filter comparison passed with
  `python -m unittest discover -s tests -p
  test_vulkan_pseudo64_consumers.py -k test_send_preset_presentation_full_filter
  -v` (1 test). The integration wrapper now includes the Timing fetch header
  required by the RGB filter frame helper.

See [Stage 3 evidence](CONTRACT_FETCH_MIGRATION_EVIDENCE.md) for RF and PCE
troubleshooting and bounded results. The RF production routes still use legacy
CV display nodes; renders are not matched comparisons.

Follow the [dependency map](CONTRACT_FETCH_DEPENDENCY_MAP.md) for fetch/stage
invariants and domain, alias, allocation and producer requirements.

**Exit:** all in-scope graphs use the fetch contract where required, with no
production consumer fallback or generated-profile lookup replacing its send.
Profile selection remains in the producer, and computation placement and
image/size bindings satisfy the requirements above. Applicable established tests,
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
