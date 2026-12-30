# Contract Fetch Legacy Removal Inventory

## Status and scope

This inventory supports Stage 5 step 2 of the [migration plan](CONTRACT_FETCH_MIGRATION_PLAN.md).
It lists what the removal would delete, what it would orphan, and what must be
kept despite a legacy-like name. It is a planning record: no source, build,
test or script was changed to produce it. Step 3 performs the removal under the
execution protocol in section 11.

The user has confirmed decisions D1–D14 (section 10). Scope added by D13 (remove
version 1015 support) and D14 (remove the prototype `-send` presets) is in
sections 1, 2, 3e, 6, 8c and 11. D15, the rename of the 1015 width constant
to `CFETCH_TIMING_MIN_WIDTH`, is confirmed. Gate G0 resolved the D9 caller check (section 11a).

The [Stage 1 source inventory](CONTRACT_FETCH_INVENTORY.md) remains historical
evidence. It names the 15 legacy shaders, but it predates the Stage 3 route
migration and does not cover includes, symbols, generated code, scripts, tools
or tests. This document supersedes it for removal scope only.

Findings: production inputs select no legacy shader, so removal changes no
production preset graph. The remaining work is deleting unreferenced sources,
retiring the deprecated timing transport and its test-only consumers, removing
version 1015 support, removing the redundant `-send` presets, and rebuilding
packages that are currently stale (see [section 8](#8-package-cleanup-state-and-gate)).
No regression was found. Nothing was fixed because nothing needed fixing.

## Snapshot and method

- Analyzed at `HEAD` `287d296` with a clean worktree.
- Line numbers and file lists were taken from the analysis pass, not re-read
  for every row. Gate G3 (section 11a) re-checks each cited line and each file
  list against the tree before any edit. A mismatch means the inventory is
  updated first.
- Shader graph: every `presetdata/input/**/*.json` `pipelines` entry was
  followed to its `presetdata/pipelines` shader names. Every `#include` in
  `shaders/**/*.slang` and `shaders/**/*.inc` was resolved (zero unresolved).
- Keep roots: the input-reachable pipelines plus the three Famicom test-only
  pipelines (`sys/famicom-*.json`). Legacy roots: `sys/pce-cv.json`,
  `sys/pce-cv-iq.json`, every `legacy-*.slang`, and `frameh.slang`.
  A file is removable when legacy-reachable and not keep-reachable.
- Symbols: function, `#define`, `struct` and `#pragma parameter` definitions
  in shader sources. A symbol is orphaned when it is defined in a kept file,
  has no use in kept files or `presetdata/**/*.json`, and is used in a removable
  file. Test shaders and Python tests were classified separately (section 6).
- `main`, `legacy_*` local variables and comment text were excluded from
  symbol counts. Name decisions are in section 9.
- `-send` and 1015 coverage: every input preset was compared with its base
  counterpart (pipeline list, parameter sets, pipeline shader maps and options).
  Every `1015` token in `shaders/`, `tests/`, `scripts/`, `presetdata/`, and
  `tools/` was listed.

## Definitions

- **Legacy path:** the in-tree comparison route that predates the contract
  fetch migration: legacy shader sources, the FrameH fallback, legacy PCE
  pipelines, and the deprecated timing transport readers.
- **Removable:** reachable only from legacy paths, or redundant under D13/D14;
  deleted in Step 3.
- **Keep:** reachable from production or the Famicom validation graphs.
- **Naming-only:** contains the word "legacy" but is production behavior or a
  test-local name. Renames are listed in section 9.
- **Pre-existing unreached:** not reachable from any pipeline before or after
  removal. Not caused by this removal; out of scope unless decided separately.

## 1. Removal inventory

| ID | Path | Evidence | Removal action |
| --- | --- | --- | --- |
| L1 | Legacy PCE pipelines `presetdata/pipelines/sys/pce-cv.json`, `sys/pce-cv-iq.json` | Selected by no input. Production PCE inputs use `sys/pce-cv-send.json` and `sys/pce-cv-iq-send.json`. | Delete both. |
| L2 | Legacy shader sources: 15 `shaders/legacy-*.slang` | Five are used only by L1 (`legacy-sys-sync`, `legacy-noise-dac`, `legacy-noise-txrx-dsp`, `legacy-sys-bandlimit-cv`, `legacy-sys-ybr-yc3-pixel`). Ten are referenced by no pipeline at all: dead source still copied into `out/shaders`. | Delete all 15. |
| L3 | FrameH comparison shader `shaders/frameh.slang` | Used only by L1. Contains the `TIMING_SEND_ENABLE` parameter (line 50) and the fallback branch that calls `get_frameh_state()` when the send is off (lines 117-125, 156-157). Production FrameH is `frameh-fetch.slang`. Its 1015 branches (lines 158, 181) go with it. | Delete the file. Its parameter and fallback go with it. |
| L4 | Deprecated timing reader include `shaders/include/timing-send-read.inc` | Every function is marked DEPRECATED. No production caller. Included by `timing-send.inc` (line 24). Its version 1015 branch (line 32) goes with it. | Delete the file. |
| L5 | Deprecated readers in `shaders/include/timing-send.inc` | `timing_send_read_frameh`, `timing_send_sync_dimensions`, `timing_send_raster_exception`, `timing_send_clamp_porch_end`, `timing_send_beam_active_top` are DEPRECATED with no production caller. `timing_send_frameh_record` (line 31) is called by production `shaders/send-timing.slang:135`. | Delete the five readers and the include of L4. Keep `timing_send_frameh_record` (section 9). |
| L6 | Stub include `shaders/include/timing-send-raster.inc` | Defines only a guard. Included by `display-raster-timing.inc` (line 18), and two test shaders define its guard to suppress it. | Delete the file, its include, and the test defines. |
| L7 | Transport test harness and shaders | Only L4, L5 and L6 consumers (section 6). | Port one test to cfetch (D3); retire the rest (section 6a). |
| L8 | Obsolete generated outputs and their cleanup | `generate_timing_profiles.py` (lines 1201-1210) still removes `timing-profiles.inc`, `timing-profile-data.inc`, `timing-raster-position.inc` from the output directory. Nothing generates them now. | Remove the cleanup list after one clean build. Delete the stale source prototype `shaders/include/timing-raster-position.inc`. |
| L9 | Version 1015 support scaffolding (D13) | `cfetch-timing.inc`: `CFETCH_TIMING_VERSION_1015` (line 30) and its branches in `cfetch_timing_valid` (lines 46-49), `cfetch_timing_raster_exception` (164), `cfetch_timing_exception_count` (181), `cfetch_timing_exception_offset` (197), `cfetch_timing_exception` (218) and the state exception branch (405). Width-11 guard `CFETCH_TIMING_1015_WIDTH` is used in 38 shader and include files. 1015 cases appear in `test_contract_fetch_api.py` and `test_timing_texture_transport.py`, plus `timing-producer.frag.in:45`, `timing-validation-reader.frag:11` and `reference-beam-width.comp:22`. No generator emits 1015. | Remove the 1015 constant and branches. Keep the 1016 path. Replace the width guard per D15 (section 9b). Behavior: a width-11 texture with version 1015 becomes invalid. The 1016 minimum (11 fixed records) is unchanged. |
| L10 | Prototype `-send` input presets (D14) | `presetdata/input/consumer/pce-cv-send.json`, `consumer/pce-rf-send.json`, `professional/pce-cv-send.json`, `professional/pce-rf-send.json`. Each matches its base preset (`pce-cv.json`, `pce-rf.json`) in parameter sets and pipeline list, except that it selects `disp/crt-cv-sd-send.json` where the base selects `disp/crt-cv-sd.json`. Packaged outputs: `out/presets/{consumer,professional}/pce-rf-send.slangp` and `pceav-send.slangp`, and `out-trim/presets/{consumer,professional}/pceav-send.slangp`. | Delete the four inputs. Their packaged presets disappear on rebuild. The PCE pipelines `sys/pce-cv-send.json` and `sys/pce-cv-iq-send.json` stay: the base presets use them. |
| L11 | Redundant display pipeline `presetdata/pipelines/disp/crt-cv-sd-send.json` | Its shader map and options equal those of `disp/crt-cv-sd.json`; check its remaining keys at G1. Its only input consumers are the L10 presets. Test consumers are listed in section 6. | Delete after L10, after the test edits in section 6, and after G5. |

## 2. Shader, include, and preset removal set

Removable files (18 shader and include files), all reachable only from L1-L3:

| File | Path |
| --- | --- |
| `frameh.slang` | `shaders/frameh.slang` |
| 15 `legacy-*.slang` | `shaders/legacy-beam.slang`, `legacy-display-clamp-ybr.slang`, `legacy-display-clamp-yc.slang`, `legacy-display-cv.slang`, `legacy-display-ybr-filter.slang`, `legacy-display-yc-demod.slang`, `legacy-display-yc-sharpen-amp.slang`, `legacy-framev.slang`, `legacy-noise-dac.slang`, `legacy-noise-txrx-dsp.slang`, `legacy-noise-txrx-pixel.slang`, `legacy-phosphor-trichrome.slang`, `legacy-sys-bandlimit-cv.slang`, `legacy-sys-sync.slang`, `legacy-sys-ybr-yc3-pixel.slang` |
| `include/beam-frame.inc` | Only `legacy-beam` |
| `include/display-ycc-frame.inc` | Only legacy display shaders |

Other removed files, outside the shader graph:

| File | Reason |
| --- | --- |
| `include/timing-send-read.inc`, `include/timing-send-raster.inc` | L4, L6 |
| `presetdata/pipelines/sys/pce-cv.json`, `sys/pce-cv-iq.json` | L1 |
| `presetdata/pipelines/disp/crt-cv-sd-send.json` | L11 |
| `presetdata/input/{consumer,professional}/pce-cv-send.json`, `pce-rf-send.json` (4 files) | L10 |
| `out/presets/**/pce-rf-send.slangp`, `pceav-send.slangp` and `out-trim/presets/**/pceav-send.slangp` | Rebuilt from L10; no manual deletion |

Also removed with L4-L6 and L9 (after Step 3 edits): `include/timing-send-read.inc`,
`include/timing-send-raster.inc`, and the 1015 branches of `cfetch-timing.inc`.

Edits to kept files that follow from the removal:

- `shaders/include/display-raster-timing.inc:18`: drop `#include "timing-send-raster.inc"`.
- `shaders/include/timing-send.inc`: drop the include on line 24 and the five
  readers (L5); keep the guard, `frameh-state.inc` include and
  `timing_send_frameh_record`. After the edit this file is the only
  `timing-send*.inc` left in the package.
- `shaders/include/contract-timing.inc`: drop `contract_field` and
  `contract_pixel_clock` (orphaned; section 3).
- `shaders/include/cfetch-timing.inc`: remove L9. Update the comments at lines
  23, 34, 65, 177 and 193 that describe 1015 payloads.
- 38 shader and include files that use `CFETCH_TIMING_1015_WIDTH` as the width
  guard: change the guard per D15 (section 9b). Their list is in section 3e.

Kept files with reachability caveats (not removed):

- `shaders/include/frameh-state.inc`: keeps the function renamed from
  `frameh_legacy_state()` to `get_frameh_state()` (section 9). Production
  `send-timing.slang:76` calls it. Its FRAMEH_STATE definitions stay.
- `shaders/frameh-fetch.slang`: production FrameH. Its `DEBUG_FRAME_HEADER`
  becomes orphaned (section 3). Its 1015 branch (line 149) goes with L9.
- `shaders/include/famicom-raster.inc`, `shaders/famicom-rgb.slang`: used by
  Famicom test-only graphs. Keep.
- `sys/pce-cv-send.json` and `sys/pce-cv-iq-send.json` pipelines: production.
  Their names contain `-send`, but they are not prototypes and are not removed.

Pre-existing unreached files (24), not caused by the removal and not in scope
unless decided separately (decision D8):

`3do-interpolation.slang`, `agc.slang`, `display-input-ypbpr.slang`,
`display-ypbpr.slang`, `famicom-special.slang`, `stock.slang`, `sum.slang`,
`sys-clamp.slang`, `tools/hdr-test.slang`, `menus/menu-base.slang` (used by
`tests/harness/build-shader-presets.py` as `MENU_BASE`),
`menus/parameters/adc-user-input-ypbpr.inc`, `zzz-display-ypbpr.inc`,
`zzz-famicom.inc`, `zzz-special-3do.inc`, `include/system-setup.inc`,
`include/p64-phase.inc`, `p64-phase-fast.inc`, `p64-profile.inc`,
`p64-raster.inc`, `p64-real.inc`, `p64-sampling.inc`, `p64-width.inc`,
`include/timing-profile-reference.inc` (test-oracle prototype, decision D4),
`include/timing-raster-position.inc` (obsolete, L8).

## 3. Symbol inventory

### 3a. Kept-file symbols orphaned by removal (18)

Each must be deleted with its edit in Step 3. All are `#define` debug-header
guards or helpers whose only users are removable files:

| Symbol | Defined in (kept) | Only removable user |
| --- | --- | --- |
| `DEBUG_BEAM_HEADER` | `beam.slang`, `beam-vga.slang` | `legacy-beam` |
| `DEBUG_CLAMP_YBR_HEADER` | `display-clamp-ybr.slang` | `legacy-display-clamp-ybr` |
| `DEBUG_CLAMP_YC_HEADER` | `display-clamp-yc.slang` | `legacy-display-clamp-yc` |
| `DEBUG_DAC_NOISE_HEADER` | `noise-dac.slang` | `legacy-noise-dac` |
| `DEBUG_DISPLAY_COMPOSITE_PREFILTER_HEADER` | `display-cv.slang` | `legacy-display-cv` |
| `DEBUG_DISPLAY_SVIDEO_DEMOD_HEADER` | `display-yc-demod.slang` | `legacy-display-yc-demod` |
| `DEBUG_DISPLAY_SVIDEO_FILTER_HEADER` | `display-ybr-filter.slang` | `legacy-display-ybr-filter` |
| `DEBUG_FRAMEV_HEADER` | `framev.slang` | `legacy-framev` |
| `DEBUG_FRAME_HEADER` | `frameh-fetch.slang` | `frameh.slang` |
| `DEBUG_PHOSPHOR_TRICHROME_HEADER` | `phosphor-trichrome.slang` | `legacy-phosphor-trichrome` |
| `DEBUG_RGB_NOISE_HEADER` | `noise-trace.slang`, `noise-txrx-dsp.slang`, `noise-txrx-iq.slang`, `noise-txrx-pixel.slang` | `legacy-noise-txrx-dsp`, `legacy-noise-txrx-pixel` |
| `DEBUG_SHARPEN_HEADER` | `display-yc-sharpen-amp.slang` | `legacy-display-yc-sharpen-amp` |
| `DEBUG_SYS_COMPONENT_YC_HEADER` | `sys-ybr-yc.slang`, `sys-ybr-yc3-pixel.slang`, `sys-yc.slang` | `legacy-sys-ybr-yc3-pixel` |
| `DEBUG_SYS_CV_BANDLIMIT_HEADER` | `sys-bandlimit-cv.slang` | `legacy-sys-bandlimit-cv` |
| `clamp_state` | `include/clamp.inc` | legacy clamp shaders |
| `contract_field` | `include/contract-timing.inc` | `frameh.slang` |
| `contract_pixel_clock` | `include/contract-timing.inc` | `frameh.slang` |
| `noise_frame` | `include/noise-frame.inc` | legacy noise shaders |

Shared symbols that look legacy-heavy but stay: `TIMING_PROFILE_MODE` (52
removable uses; kept uses in `frameh-fetch.slang` and `sys-sync.slang`),
`TextureFits`, `PackedWidth`, `ClocksPerLine`, `Field`, `BLANKING_COLOR`,
`OPTION_XTALK_SAMPLE_COUNT`, `SYS_SYNC_TYPE` and the color/amp `R_X`-style
parameters.

### 3b. Symbols defined only in removable files (14)

Deleted with their files; no edits:

`BEAM_FRAME_INC`, `beam_frame` (`include/beam-frame.inc`);
`DISPLAY_YCC_FRAME_INC`, `display_ycc_frame` (`include/display-ycc-frame.inc`);
`DSP_OUTPUT_FS`, `DSP_WORKING_FS` (legacy beam / yc shaders);
`FieldCount`, `TIMING_SEND_ENABLE`, `V_FREQ` (`frameh.slang`, with `V_FREQ`
also in legacy display and sync shaders);
`HAS_SUBFRAMES`, `compute_framev_state` (`legacy-framev.slang`);
`NoiseTxRxState` (`legacy-noise-txrx-dsp.slang`, `legacy-noise-txrx-pixel.slang`);
`compute_noise_state` (`legacy-noise-dac.slang`);
`compute_sync_state` (`legacy-sys-sync.slang`).

### 3c. Deprecated transport readers with test-only consumers

Defined in kept files, no production caller, consumed only by the transport
test shaders and harness (section 6). Deleted with L4-L5. Each has a named
cfetch replacement, taken from its DEPRECATED comment (used in section 6a):

| Deprecated reader | File | Replacement |
| --- | --- | --- |
| `timing_send_valid` | `timing-send-read.inc` | `cfetch_timing_valid` |
| `timing_send_sample_geometry` | `timing-send-read.inc` | `cfetch_timing_sample_geometry` |
| `timing_send_working_width` | `timing-send-read.inc` | `cfetch_timing_working_width` |
| `timing_send_output_width` | `timing-send-read.inc` | `cfetch_timing_output_width` |
| `timing_send_output_sample_rate` | `timing-send-read.inc` | `cfetch_timing_output_sample_rate` |
| `timing_send_field_rates` | `timing-send-read.inc` | `cfetch_timing_field_rates` |
| `timing_send_working_geometry` | `timing-send-read.inc` | `cfetch_timing_working_geometry` |
| `timing_send_horizontal_frequency` | `timing-send-read.inc` | `cfetch_timing_horizontal_frequency` |
| `timing_send_yc_signal` | `timing-send-read.inc` | `cfetch_timing_yc_signal` |
| `timing_send_read_frameh` | `timing-send.inc` | `cfetch_timing_frameh_state` |
| `timing_send_sync_dimensions` | `timing-send.inc` | `cfetch_timing_sync_dimensions` |
| `timing_send_raster_exception` | `timing-send.inc` | `cfetch_timing_raster_exception` |
| `timing_send_clamp_porch_end` | `timing-send.inc` | `cfetch_timing_clamp_porch_end` |
| `timing_send_beam_active_top` | `timing-send.inc` | `cfetch_timing_beam_active_top` |

### 3d. Pre-existing zero-use symbols (out of scope)

The keep-file scan found 122 symbols with no kept-file use. Eighteen are
orphaned by removal (3a). The other 104 have no removable use either. Most
are menu header macros (`*_HEADER` in `menus/parameters/*.inc`), unused debug
guards, and unused `cfetch_timing_*` and `include/*.inc` helpers such as
`cfetch_timing_version` and `gaussian3`. They are not caused by legacy
removal. Leave them unless a separate cleanup covers them (D8).

### 3e. Version 1015 symbols (D13, D15)

- `CFETCH_TIMING_VERSION_1015` (`cfetch-timing.inc:30`): removed. Uses are in
  `cfetch-timing.inc` (lines 48, 164, 181, 197, 218, 405), `frameh-fetch.slang:149`,
  and `frameh.slang:181` (removed with L3).
- `CFETCH_TIMING_1015_WIDTH` (`cfetch-timing.inc:24`): the width-11 guard.
  Used in 38 files (names recorded at analysis; G3 re-checks the set): `display-cv-rf-iq.slang`, `display-cv.slang`,
  `display-iq-filter.slang`, `display-ybr-filter.slang`, `display-yc-demod.slang`,
  `display-yc-sharpen-amp.slang`, `frameh-fetch.slang`, `framev.slang`,
  `noise-dac.slang`, `noise-trace.slang`, `noise-txrx-dsp.slang`,
  `noise-txrx-iq.slang`, `noise-txrx-pixel.slang`, `phosphor-trichrome.slang`,
  `send-display-setup-yc.slang`, `send-system-component-setup.slang`,
  `send-system-rf-transmit-setup.slang`, `send-system-setup.slang`,
  `send-system-yc-filter-setup.slang`, `sys-bandlimit-cv.slang`,
  `sys-bandlimit-vga.slang`, `sys-bandlimit.slang`, `sys-cv-rf-iq.slang`,
  `sys-iq-filter.slang`, `sys-sync.slang`, `sys-ybr-yc.slang`,
  `sys-ybr-yc3-pixel.slang`, `sys-ybr.slang`, `sys-yc-amp.slang`,
  `sys-yc-chroma-filter.slang`, `sys-yc-luma-filter.slang`, `sys-yc.slang`,
  `frameh.slang` (removed), and the includes `display-beam-frame.inc`,
  `display-clamp-setup.inc`, `display-rgb-filter.inc`, `send-system-bandlimit-setup.inc`.
  The value 11 equals `CFETCH_TIMING_1016_RECORD_COUNT`, so the 1016 minimum is
  unchanged. The guard is replaced per D15.
- `CFETCH_TIMING_1016_RECORD_COUNT` (`cfetch-timing.inc:22`): kept. It is the
  1016 fixed record count.
- The `timing_size.x < CFETCH_TIMING_1015_WIDTH` guards also appear in
  `tests/shadercases/integration/timing-validation-reader.frag:11`. Edit it with
  the same rename.

## 4. Generated and build outputs

| Output | Generator | Consumer | Action |
| --- | --- | --- | --- |
| `out/shaders/include/timing-selection.inc` and eight other `timing-*.inc` | `generate_timing_profiles.py` | production shaders | Keep. |
| `out/shaders/include/filter-taps.inc`, `rf-taps.inc`, `rf-cheb-taps.inc` | `generate_filter_taps.py` | production shaders | Keep. |
| `timing-profile-reference.inc` (test oracle) | `generate_source_parts(include_reference=True)` | test shaders; `tests/harness/vulkan_compute.py` | Keep while the oracle tests are kept (D4). `build.py` does not emit it. |
| `timing-test-profiles.inc`, `timing-test-profile-data.inc` | `tests/harness/vulkan_compute.py` (lines 115-132) | test shaders only | Keep with the oracle. |
| `timing-profiles.inc`, `timing-profile-data.inc`, `timing-raster-position.inc` (stale names) | none | none | Remove the generator cleanup list (L8). |
| `tests/presetdata/shaders.json` | Checked-in catalog, not generated. Loaded and validated by `tests/harness/build-shader-presets.py`. | tests | Edit by hand, then run the harness validation (section 6). |

No generator and no packaged timing output emits version 1015. The producer
`send-timing.slang` writes version 1016 only.

## 5. Scripts and tools

- `scripts/generate_timing_profiles.py`: remove the `obsolete_names` cleanup
  (lines 1201-1210) after one clean build. Keep `include_reference` (the test
  harness depends on it). Keep the mode-0 sentinel; its `legacy` parameter is renamed per section 9.
- `scripts/lint/*`, `scripts/lint_shaders.py`, `scripts/generate_filter_taps.py`,
  `scripts/rf_taps.py`, `scripts/run_unittests.py`,
  `scripts/test_parallelization_baseline.py`, `scripts/test_results.py`,
  `scripts/unittest_process_guard.py`, `scripts/lint_py.py`: no legacy
  references. Lint matches on `p64`/`pseudo64` names are unrelated to this removal.
- `tools/*` (`colormatrixcalc.R`, `gaussian601.py`, `kaiser601.py`,
  `phosphorweights.R`, `sharpen_plotter.py`, `swap_hex_digits.py`) and
  `shaders/tools/hdr-test.slang`: no legacy references. Nothing orphaned.
- `build.py`: copies all of `shaders/` into `out/`. Removing the 18 files is
  enough; there is no shader list to edit. The `ignore_prototypes` list names
  `timing-*.inc` prototypes and must drop `timing-raster-position.inc` once it
  is deleted.
- `build-trim.py`: contains no shader names. It needs a rebuild after
  `build.py` but no edits. See section 8a for its cleanup rules.

## 6. Tests and fixtures

Action key: **remove** = deleted with its orphaned dependency; **edit** = change
in place; **retain** = unaffected by removal (listed because it matched a token
search).

| Path | Dependency | Action |
| --- | --- | --- |
| `tests/presetdata/shaders.json` | 15 `legacy-*` entries and a `frameh.slang` entry (line 29) | edit: drop them; keep `frameh-fetch.slang`. Validate with `build-shader-presets.py`. |
| `tests/shader_tests/consumer_precision/support.py` (256-259) | `legacy-noise-txrx-pixel`, `legacy-noise-txrx-dsp`, `legacy-sys-ybr-yc3-pixel` keys in a shader-index map | edit: drop the keys. |
| `tests/test_build.py` (28) | `"legacy-beam"` in `beam_shaders` | edit: drop the name. |
| `tests/test_shader_compilation_presets.py` (174-176, 223-227) | `frame == "frameh"` branch; `sys/pce-cv-iq.json` legacy mapping | edit: drop the legacy branches. |
| `tests/test_shader_compilation_presets.py` (156-157, 209, 278, 307) | `-send` preset names and `disp/crt-cv-sd-send.json` as the CV SD pipeline | edit under G5: re-point to `disp/crt-cv-sd.json` or drop the `-send` case. |
| `tests/test_retroarch_harness.py` (2273-2311) | `frameh.slang` as a synthetic path string | retain: string fixtures, no file dependency. |
| `tests/test_retroarch_harness.py` (144-145) | Packaged `consumer/pceav-send.slangp` and `professional/pceav-send.slangp` mapped to `pce` | edit under G5: drop the `-send` entries. |
| `tests/test_retroarch_harness.py` (169, 314-344) | Test `test_legacy_local_portable_settings_are_rejected`; fixture `sfc-legacy.slangp` | retain; rename both (section 9b). |
| `tests/shader_tests/consumer_precision/test_consumer_presentation.py` (403, 498, 572, 620, 714, 754, 758-759, 817, 909) | Case filters on `disp/crt-cv-sd-send.json` and the four `-send` input presets | edit under G5. Cases that compared the `-send` pipeline with the base are redundant under D14 and are retired. Cases that test the base are re-pointed. |
| `tests/shader_tests/consumer_precision/test_consumer_deskew_clamp.py` (516) | `consumer/pce-cv-send.json` case | edit under G5. |
| `tests/shader_tests/consumer_precision/test_consumer_storage_raster.py` (498-522) | `test_preset_frameh_storage` uses `reference-frameh-storage.comp` (`frameh_legacy_state` oracle) | edit: repoint to a `frameh-fetch` or cfetch oracle, calling `get_frameh_state`. |
| same file (368-) | `test_timing_send_storage_transport` uses the transport harness and L5 readers | port (D3, section 6a). |
| `tests/shadercases/integration/reference-frameh-storage.comp` (21) | `frameh_legacy_state` | edit: rename the call to `get_frameh_state`, with the test above. |
| `tests/shadercases/integration/timing-producer.frag.in` (31, 45) | `frameh_legacy_state` fallback; version 1015 record check at line 45; used by the transport harness | remove. |
| `tests/shadercases/integration/timing-texture-reader.frag` | `frameh_legacy_state` fallback; 20 L5 readers | remove after its replacement passes (G1). |
| `tests/shadercases/integration/timing-texture-reference.frag` | L5 readers | remove after G1. |
| `tests/shadercases/integration/frameh-timing-wrapper.frag.in` | `READ_STATE` wrapper for the transport harness | remove after G1. |
| `tests/shadercases/integration/timing-texture.vert` | Transport harness, and `test_consumer_storage_raster.py:1136` (famicom waveform producer) | retain. |
| `tests/shadercases/integration/timing-validation-reader.frag` (11) | 1015 width guard | edit: rename the guard per D15. |
| `tests/shadercases/integration/reference-beam-width.comp` (22) | Writes header version `1015.0` | edit: write version 1016 with the 1016 header layout. Verify the layout when editing. |
| `tests/shadercases/integration/display-setup-wrapper.frag.in` (4) | `#include "timing-send-read.inc"` | edit: drop the include. |
| `tests/shadercases/integration/reference-send-presentation.comp` (6), `send-output-length.comp` (5) | `#define TIMING_SEND_RASTER_INC` stub guard | edit: drop the define. |
| `tests/harness/timing_texture.py`; `tests/shader_tests/timing_texture/` (`__init__.py`, `support.py`, `test_timing_texture_transport.py`, `test_timing_texture_setup.py`, `test_timing_texture_phase_raster.py`) | Transport harness and about 35 test methods; 1015 cases at `test_timing_texture_transport.py` 355 and 386-421 | Classify each method under G1 before removal (section 6a). |
| `tests/experiments/shadercases/integration/timing-texture-candidate.frag`; `pseudo64-timing-consumer.slang` | `timing-send-read.inc` and L5 readers | remove. |
| `tests/experiments/harness/pseudo64_profile_geometry_experiment.py` (238-239) | Copies `timing-send-read.inc` into a case | edit: drop that entry. |
| `tests/shadercases/integration/reference-frame-callers.comp`, `reference-profile-api.inc`, `reference-profile-storage.inc`; `tests/shadercases/unit/pseudo64-profile-api.comp`, `pseudo64-width-storage.comp` | `timing-profile-reference.inc` oracle | retain (D4). |
| `tests/test_generators.py` (186-202) | `include_reference` oracle | retain. |
| `tests/harness/vulkan_compute.py` (115-132) | Generates the oracle test includes | retain. |
| `tests/harness/profile-librashader.py`, `tests/test_librashader_profile.py` | Compare a candidate package against a `--legacy` package path argument | retain as external-package tooling (D2). They do not depend on in-tree legacy shaders. |
| `tests/shader_tests/consumer_precision/test_consumer_presentation.py` (400, 578-580) | Docstring and `"packaged-legacy-mode-0"` string | retain; rename the string (section 9b). |
| `tests/test_contract_fetch_api.py` (49-434) | 1015 cases in the timing, FrameH, setup and exception tests; `test_timing_exception_records` (258) loops over 1015 and 1016 | edit: remove the 1015 cases and branches (D13). Keep the 1016 cases. Add the negative test in section 6a. |
| `tests/test_contract_fetch_api.py` (431) | `cfetch_display_clamp_setup_legacy_phase` | edit: rename the function call per section 9b. |
| `tests/experiments/*`, `tests/harness/*pseudo64*`, `tests/test_vulkan_pseudo64_*` | p64/pseudo64 prototype workstream | out of scope. Not orphaned by removal. |
| `tests/harness/famicom_waveform.py`, `test_consumer_famicom.py`, `famicom-*` shadercases | Famicom test-only graphs (migrated to `frameh-fetch`) | retain. |

## 6a. Replacement coverage (D3, D12, D13)

D3 ports `test_timing_send_storage_transport` to a cfetch reader and retires
the rest of the transport set. The ported reader is
`tests/shadercases/integration/timing-cfetch-reader.frag` (new), built on
`shaders/include/cfetch-timing.inc` and the same producer
(`send-timing.slang`). Its oracle is `presetdata/timing-profiles.json` with
the independent expected-value arithmetic already in the tests, not the removed
`frameh_legacy_state` path. Port the assertions below before deleting the
transport harness (G1).

| Assertion group | Current assertions (transport test file, line) | cfetch replacement | Required check |
| --- | --- | --- | --- |
| FrameH state | mode id, interlace, parity, pattern and exception flag (`test_timing_texture_transport.py` 117-122, 178-194) | `cfetch_timing_frameh_state`, `cfetch_timing_raster_pattern`, `cfetch_timing_header` | Equal to the JSON profile for every mode in the catalog. |
| Storage and packed widths | expected storage count and packed power of two from field clocks (storage test 368-388); working, output widths and rate (transport 47-54) | `cfetch_timing_frame_storage`, `cfetch_timing_working_width`, `cfetch_timing_output_width`, `cfetch_timing_output_sample_rate` | Equal to the exact-arithmetic expected values, with the same ceiling and power-of-two rules. |
| Timing geometry | sample and working geometry; VGA geometry from the transported clock (transport 208-230); horizontal frequency | `cfetch_timing_sample_geometry`, `cfetch_timing_working_geometry`, `cfetch_timing_horizontal_frequency`, `cfetch_timing_field_rates` | Equal to the JSON geometry and clock for each mode and height. |
| Exception and raster records | exception count, single and multi-tail records (transport 232-258) | `cfetch_timing_exception_count`, `cfetch_timing_raster_exception`, `cfetch_timing_exception`, `cfetch_timing_exception_layout` | Equal to the JSON exception table for 1016 layouts. 1015 records are no longer part of the contract (D13). |
| Invalid or missing texture | header and size validation, short 1016 header (transport 124-137); invalid profile invalidates scalar send (139-144); profile zero does not crash the producer (196-207) | `cfetch_timing_valid`, `cfetch_timing_header`, `cfetch_timing_version` | Same outputs as now: validity zero, the flag zero, NaN scalars for invalid input, no crash for profile zero. |
| Version 1015 removed (D13, G4) | 1015 cases in `test_contract_fetch_api.py` (49-434) and the transport file (355, 386-421) | `cfetch_timing_valid` with version 1016 only | A texture with version 1015 and width 11 is invalid. A width below 11 is invalid. The 1016 boundary holds: width `11 + count` is valid, one less is invalid. |

Not in the list above, and therefore a gap resolved by D12 (classify each method under G1):
the transport file also contains Famicom gate state and decisions (260-311),
IQ geometry (313-), field and subframe rates (146-176), selected-mode changes
(178-194), and catalog-wide mode and scan payloads, 41 cases (64-122). The
timing-texture setup file (14 methods) and phase-raster file (8 methods) use the
same harness. Their dependence on the deprecated readers is not yet classified.

## 7. Documentation references

Counts are lines matching removal tokens. Historical records stay unless a
later decision says otherwise.

Contributor-facing, to update in Step 3 after line review:

- `doc/VULKAN_SHADER_TEST_PLAN.md` (3)
- `doc/LIBRASHADER_COMPATIBILITY.md` (3)
- `doc/MIPMAPPING_COMPATIBILITY_PLAN.md` (3)
- `doc/RETROARCH_NIGHTLY_COMPATIBILITY.md` (2), and its `-send` preset mentions
- `doc/LIBRASHADER_COMPATIBILITY_TESTING.md`, `-send` preset mentions
- `doc/test/TEST_PARALLELIZATION_PLAN.md`, `-send` preset mentions
- `doc/theory/rendering.md` (1)
- `doc/TIMING_API_COMPILATION_PLAN.md` (2), `doc/TIMING_CONTRACT_IMPLEMENTATION_PLAN.md` (1), `doc/TIMING_PROFILES_PLAN.md` (1)

Live contract documents, updated in Step 3 (not historical; D13, D16):

- `doc/cfetch/CONTRACT_FETCH_SENDS.md` (D16, live). It is a live contract
  document, but it describes the prototype. Edits: line 20 Timing row to the
  1016 layout only (the 1015 column value is removed); lines 32-33 PCE routes to
  `sys/pce-cv-send.json` and `disp/crt-cv-sd.json` (`disp/crt-cv-sd-send.json`
  is removed under L11); lines 41 and 50-66 remove the prototype `timing-send.inc`
  and `timing-send-read.inc` statements, the 1015 record table, and the
  historical `timing_send_valid()` 1015 statement, and state the 1016 layout;
  lines 101-112 drop the 1015 span and one-exception statements and keep the 1016
  rules. Keep a short pointer to the historical prototype record
  (`PCE_TIMING_SEND_PROTOTYPE_PLAN.md`) instead of prototype routes.
- `doc/cfetch/CONTRACT_FETCH_API.md`: all 1015 mentions must be removed:
  lines 28, 52, 116, 118, 128, 143 and 266 (seven lines). Rewrite the
  "legacy" wording at lines 146, 229, 256 and 308 only where it describes
  removed behavior.
- `doc/cfetch/CONTRACT_FETCH_MIGRATION_PLAN.md`: the status text that calls 1015
  "compatibility-only" (around line 6) and the Stage 5 compatibility scope.

Historical records, keep (D11: allowed under P7 in the full package; the
trimmed package keeps only `doc/PARAMETERS.md`):

- `doc/PCE_TIMING_SEND_PROTOTYPE_PLAN.md` (14) describes the migrated PCE route,
  including the prototype `-send` presets
- `doc/p64/*` (stage reports, 1-16 hits each)
- `doc/cfetch/CONTRACT_FETCH_BASELINE.md` and `CONTRACT_FETCH_INTEGRATION_MATRIX.md` (D16,
  historical evidence). Retain the bodies. Their `-send` rows (BASELINE 36-37,
  45-46, 138-139; MATRIX 151-152, 171-172) stay as the record of the Stage 4
  comparison. Add one superseded note at the top of each: the `-send` routes
  and `disp/crt-cv-sd-send.json` were removed in Step 3 (D14), so BASELINE
  commands at 138-139 cannot be rerun on the new tree.
- `doc/cfetch/CONTRACT_FETCH_INVENTORY.md`, `CONTRACT_FETCH_MIGRATION_EVIDENCE.md`,
  `CONTRACT_FETCH_MIGRATION_DISCUSSION.md`, `CONTRACT_FETCH_DEPENDENCY_MAP.md`
  (historical by default, flagged; the user did not classify these four
  individually). DEPENDENCY_MAP lines 119-120 name the prototype `send/` graph
  and remain historical under this default.
- This document (historical once Step 3 is complete).

## 8. Package cleanup, state and gate

### 8a. What each build command clears

| Command | Clears before writing | Writes | Consequence |
| --- | --- | --- | --- |
| `python build.py` (with or without `--lint-shaders`) | Deletes all of `out/` (`prepare_out_folder`, `shutil.rmtree(OUT)`) before recreating it. | `out/` in full: presets, shaders, share, config, doc. | Removed legacy files and `-send` presets cannot survive a rebuild. This is the only clean-slate step. |
| `python build-trim.py` | Deletes `out-trim/` only (`build-trim.py:113-117`). It does not check `out/`. | Copies all of `out/` into `out-trim/`, then prunes doc (keeps `PARAMETERS.md`), some share assets, and some presets. | A stale `out/` makes a stale `out-trim/`. Run only after a successful `build.py` in the same change. |
| `python scripts/generate_timing_profiles.py` (standalone, or called by a harness) | Does not clear its output directory. It deletes only the three obsolete names. | Generated timing includes into the given directory. | Never use it to refresh package evidence. |
| `tests/harness/build-shader-presets.py` | Writes under `var/shader-compilation`. | Isolated test presets. | Not a package. Record it only as test evidence. |

Rule: package evidence is valid only from a complete `build.py` run followed by
`build-trim.py`. Never patch files under `out/` or `out-trim/` by hand.

### 8b. Current state (before Step 3)

- `out/`: presets reference no `legacy-*` shader and no `frameh.slang`. Its
  `out/shaders/` still contains all 16 removable sources, because `build.py`
  copies the whole `shaders/` tree. Packaged `-send` presets exist: four files
  under `out/presets/`.
- `out-trim/`: stale. 27 presets reference `../../shaders/legacy-*.slang`, and
  29 reference `frameh.slang`. This matches the Stage 1 count, so the trimmed
  package predates the Stage 3 migration. It also contains two `pceav-send` presets.

### 8c. Package gate after rebuild

Run each check on both `out/` and `out-trim/`. Expected results are stated
explicitly.

Scope rule: P1–P6 and P8–P11 cover executable and package content only: the
`shaders/`, `presets/` and `pipelines/` folders (where present), plus any file
names inside them. `doc/` is excluded from P1–P6, P8 and P10–P11. The shipped
`doc/` tree is governed by P7 alone, so historical records allowed by D11 do
not fail the executable checks.

| # | Check | Pattern or method | Expected |
| --- | --- | --- | --- |
| P1 | Legacy shaders, FrameH fallback and legacy PCE pipelines | In `shaders/`, `presets/` and `pipelines/`, names and contents: `legacy-[a-z]`, `frameh\.slang`, `pce-cv(-iq)?\.json` (matches `sys/pce-cv.json` and `sys/pce-cv-iq.json` from L1 only, not the `-send` pipelines) | Zero hits. |
| P2 | Transport names | In `shaders/` and `presets/`: `timing-send-read`, `timing-send-raster`, `timing_send_` | Zero for the two removed includes. `timing-send.inc` is present and contains only `timing_send_frameh_record` among `timing_send_` symbols. |
| P3 | Renamed FrameH function | In `shaders/`: `frameh_legacy_state` | Zero hits. `get_frameh_state` is defined in `shaders/include/frameh-state.inc` and called in `shaders/send-timing.slang`. |
| P4 | Old timing include names | In `shaders/` and `presets/`: `timing-profiles\.inc`, `timing-profile-data`, `timing-raster-position`, `timing-profile-reference`, `timing-test-profile` | Zero hits. Build does not emit the oracle include. |
| P5 | Indirect includes | Resolve every `#include "X"` in packaged `shaders/**` using the build's rules (same folder, `include/`, shader root). | Zero unresolved, and zero resolving to a removed file. |
| P6 | Preset and pipeline references | Every `shader<N> =` and `.slang` path in packaged `presets/**/*.slangp` must exist in the same package. | Zero missing targets. |
| P7 | Shipped documentation (sole governor of `doc/`) | Search `doc/` in the full package for the same tokens as P1–P4 and P10–P11. The trimmed package keeps only `PARAMETERS.md`. | Hits only in the historical records listed in section 7 (D11). Any hit in a contributor-facing or live contract doc from section 7 is a failure. |
| P8 | Historical packages | Search for folders named `legacy`, `candidate`, `var` or similar, and for any archive of a historical package. | None under `out/` or `out-trim/`. The preserved comparison package stays outside production; record its path and hash in the evidence (section 11f). |
| P9 | Package tree identity | SHA-256 of the tree: sorted relative paths, each with its file SHA-256, as UTF-8 lines with LF endings, then hash the whole listing. | Record the value per package. Re-running the same build must reproduce it. |
| P10 | Prototype `-send` presets (D14) | In `presets/` (both trees): file names and contents matching `pceav-send`, `pce-rf-send`, `crt-cv-sd-send`. | Zero hits. The base `pceav` and `pce` presets remain. |
| P11 | Version 1015 (D13) | In `shaders/`: `1015` in `CFETCH_TIMING_1015`, `CFETCH_TIMING_VERSION_1015`, and `1015\.0`. | Zero hits. The width guard uses the renamed constant (D15). |

## 9. Naming decisions

Symbols with "legacy" or "frameh" in the name fall into two groups. Each rename
keeps behavior: only the name changes. Usage was taken from the current tree.

### 9a. Decided

- `frameh_legacy_state()` becomes `get_frameh_state()` (D5). Definition:
  `include/frameh-state.inc:46`. Callers: `send-timing.slang:76` (production),
  `tests/shadercases/integration/reference-frameh-storage.comp:21` (edit), and
  `timing-producer.frag.in:31` and `timing-texture-reader.frag:78` (removed with
  the transport). `frameh.slang:118,123` goes with the file. No
  `get_frameh_state` exists in the tree, so the name is free.
- `timing_send_frameh_record()` (`include/timing-send.inc:31`) stays; it is called
  by production `send-timing.slang:135`. Its DEPRECATED label is wrong and is
  corrected (D6).

### 9b. Approved candidates (D9) and confirmed rename (D15)

The current names describe what the value is or was used for, so each candidate
says what the code does. One row was revised by G0 (see its note).

| Current name | Uses | Actual role | Candidate |
| --- | --- | --- | --- |
| `cfetch_display_clamp_setup_legacy_phase()` | `cfetch-display-clamp-setup.inc:119`; `clamp-timing.inc:89`; `setup-fetch-reader.frag:58`; `test_contract_fetch_api.py:431` | Returns texel 6: horizontal phase divisor (x) and multiplier (y) | `cfetch_display_clamp_setup_horizontal_phase` |
| `state.legacy_phase` (ivec2) and local `legacy_phase` | `clamp.inc:45`; `clamp-render.inc:44,73`; `clamp-timing.inc:65,89,119`; `display-clamp-setup.inc:80` | Horizontal phase ratio that offsets line starts | `horizontal_phase` (no collision in the tree) |
| `legacy` parameter of the `timing_profile_*()` functions | Declarations in `timing-properties.inc:27-44`; definitions emitted by `generate_timing_profiles.py:660-761`; caller values such as `clamp.inc:53` | Value returned for mode 0, supplied by the caller (for example, the unprofiled top blank computed from the height) | `unprofiled_value` |
| `legacy_clock_lo`, `legacy_clock_hi`, `legacy_ticks` (generator) | `generate_timing_profiles.py:895, 1010-1012` | Mode 0 constants: 13.5 MHz clock bits and subcarrier ticks | `unprofiled_clock_lo`, `unprofiled_clock_hi`, `unprofiled_ticks` |
| `legacy` bool parameter of `clamp_horizontal_window()` | `clamp-render.inc:84-88`; callers at `clamp-render.inc:152,154`, `reference-profile-clamp-reference.comp:60,62`, `send-clamp-safety.frag:52` | **Revised by G0.** All five callers pass `mode == 0`, so the flag means "unprofiled mode". When set, the sync end clamps to the active-left edge. | `unprofiled` (parameter only; the function name `clamp_horizontal_window` stays) |
| `CFETCH_TIMING_1015_WIDTH` (D15) | 38 shader and include files (section 3e) | The minimum timing texture width. Its value, 11, equals the 1016 fixed record count. | `CFETCH_TIMING_MIN_WIDTH` (value 11). It stays a separate constant from `CFETCH_TIMING_1016_RECORD_COUNT`, which counts fixed records; the two share a value but not a role. |
| Comments "mode 0 retains legacy parameters" and "zero selects the legacy ... behavior" | `generate_timing_profiles.py:438`; `phase.inc:200`; `contract-phase.inc:30`; `p64-phase.inc:10`; `p64-profile.inc:25` | Mode 0 keeps unprofiled parameters | "mode 0 keeps unprofiled parameters" / "zero selects the unprofiled ... behavior" |
| Test locals `legacy_width`, `legacy_height`, `legacy_length`, `legacy_bits`, `legacy` | `test_consumer_storage_raster.py`, `test_consumer_sampling.py`, `test_vulkan_pseudo64_api.py` | Values read from profile 0 (`profiles()[0]`) | `unprofiled_width`, `unprofiled_height`, and so on |
| Test `test_profile_send_matches_legacy_and_phase_reference` | `tests/shader_tests/timing_texture/test_timing_texture_transport.py:25` | Compares against the frameh oracle being removed | `test_profile_send_matches_json_phase_reference` if ported under D3; otherwise removed |
| Test `test_profile_invalid_and_legacy` | `test_vulkan_pseudo64_field_phase.py:251` | Invalid-mode handling and mode 0 | `test_profile_invalid_and_mode_zero` |
| Test `test_legacy_offset_equivalents` | `test_vulkan_pseudo64_field_phase.py:121` | Positive phase offsets keep their phase | `test_positive_offsets_keep_phase` |
| Test `test_legacy_local_portable_settings_are_rejected` | `test_retroarch_harness.py:169` | Local settings must move to the portable file | `test_local_settings_must_move_to_portable` |
| Summary key `full_range_comparison_with_legacy_fp64` | `pseudo64_field_phase_experiment.py:547` | Comparison against the fp64 reference | `full_range_comparison_with_fp64_reference` |
| Fixture `sfc-legacy.slangp` | `test_retroarch_harness.py:314-344` | A second preset in the ordering test | `sfc-alt.slangp` |
| String `"packaged-legacy-mode-0"` | `test_consumer_presentation.py:579` | Packaged mode 0 | `packaged-mode-0` |
| Menu label "legacy" on `IQ_TX_FILTER_MODE` | `menus/parameters/eaa-sys-rf.inc:3` | A user-visible transmitter filter variant (`rf-filter.inc:35`) | **Keep (D10).** Not a symbol. |

Rows removed by D13 (no rename; the code is deleted): `CFETCH_TIMING_VERSION_1015`,
the `is_layout_1015` test flag (`test_contract_fetch_api.py:262`), and the
comments "legacy combined" and "1015 combined payloads" in `cfetch-system-setup.inc`.

### 9c. Kept without rename

- Version 1015 support (`CFETCH_TIMING_VERSION_1015`, its width branches, and its
  test cases): removed by D13, not renamed.
- `CFETCH_SYSTEM_SETUP_LEGACY_VERSION` (2.0, `cfetch-system-setup.inc:26`): a
  system-setup payload version, not version 1015. D13 does not cover it. It stays
  unless a separate decision retires it. Its name is flagged for review.
- Local names such as `legacy_clock` in pseudo64 experiments are removed or
  kept with their experiment; they are not renamed separately.

## 10. Decisions

| ID | Question | Status and action |
| --- | --- | --- |
| D1 | Delete in-tree legacy shaders, `frameh.slang` and L1 pipelines? | Confirmed: delete. The preserved historical package remains the comparison source. |
| D2 | Keep the external-package comparison harness (`profile-librashader.py`)? | Confirmed: keep as package-agnostic tooling. |
| D3 | Retire or port `test_timing_send_storage_transport`? | Confirmed: port to a cfetch reader per section 6a. Retire the rest of the transport set, subject to D12. |
| D4 | Keep the timing-profile-reference oracle and `include_reference`? | Confirmed: keep. The test harness depends on it. |
| D5 | Rename `frameh_legacy_state`? | Confirmed: rename to `get_frameh_state` in Step 3 (section 9a). |
| D6 | Correct the DEPRECATED label on `timing_send_frameh_record`? | Confirmed: yes, during the `timing-send.inc` edit. |
| D7 | Keep the Famicom test-only graphs? | Confirmed: keep. They use `frameh-fetch` and are validation graphs. |
| D8 | Remove pre-existing unreached files (section 2) and zero-use symbols (section 3d)? | Confirmed: no. Track as a separate cleanup. |
| D9 | Approve the rename candidates in section 9b? | Confirmed. The `clamp_horizontal_window` row was revised by G0 (section 11a). |
| D10 | Keep the `legacy` label on the IQ transmitter filter option? | Confirmed: keep. |
| D11 | Ship historical docs (`doc/cfetch/`, `doc/p64/`, the timing plans) in the full package? | Confirmed: option (a). Keep them in the full package and allow the historical references listed in section 7 under P7. The trimmed package is unaffected. |
| D12 | Retire or port the transport test methods beyond the storage test (section 6a, gap)? | Confirmed: classify each method under G1. Port those that test production producer output (Famicom gate, IQ geometry, catalog payloads, field rates, mode changes). Retire only the methods that test deprecated readers alone. |
| D13 | Remove the version 1015 support scaffolding? | Confirmed by the user: it was only for development. Scope: L9, section 3e, the 1015 cases in section 6, and P11. |
| D14 | Remove the prototype `-send` presets? | Confirmed by the user: they are redundant. Scope: L10 and L11, the test edits under G5, and P10. The PCE pipelines `sys/pce-cv-send.json` and `sys/pce-cv-iq-send.json` stay. |
| D15 | Rename `CFETCH_TIMING_1015_WIDTH` to `CFETCH_TIMING_MIN_WIDTH` (section 9b)? | Confirmed by the user. The constant keeps value 11 and stays separate from `CFETCH_TIMING_1016_RECORD_COUNT`. |
| D16 | Classify `CONTRACT_FETCH_SENDS.md` and the prototype routes in `CONTRACT_FETCH_INTEGRATION_MATRIX.md` and `CONTRACT_FETCH_BASELINE.md` (section 7). | Confirmed by the user, in part. SENDS is **live**, not in the D11 historical allowlist: it is updated under section 7. The matrix and baseline are **historical evidence**: bodies retained, superseded note added. The four other `doc/cfetch/` records default to historical and are flagged for confirmation. |

## 11. Step 3 execution protocol

Each step keeps the production graph unchanged and is verified before the next
step starts. Gates are ordered: G0, G1, G2, G3, G4 and G5 before any deletion.

### 11a. Pre-edit gates

- **G0 (resolved): D9 caller check.** Searched every caller of
  `clamp_horizontal_window()`: `clamp-render.inc:152,154`,
  `reference-profile-clamp-reference.comp:60,62` and `send-clamp-safety.frag:52`.
  All five pass `mode == 0` for the flag. The approved candidate
  `clamp_end_to_active_left` named the function's effect, not the flag, and was
  revised to rename the parameter `unprofiled`.
- **G1: transport coverage.** Before deleting any transport file:
  1. Run the current transport, storage and setup tests on the baseline
     revision. Record each method's result as a pass, fail or skip, with the
     GPU backend used. A skip is not a pass.
  2. Classify every method in `tests/shader_tests/timing_texture/` and
     `test_timing_send_storage_transport` as port, retire or not-applicable,
     with a reason. This includes the 1015 cases (D13) and the D12 methods.
  3. Build `timing-cfetch-reader.frag` and run the ported assertions (section 6a)
     against the same JSON oracle. They must pass on the baseline producer before
     the transport reader is removed.
  4. Check the remaining keys of `disp/crt-cv-sd-send.json` against
     `disp/crt-cv-sd.json`, to confirm L11.
- **G2: graph baseline.** Record the input-reachable pipelines (27 before D14),
  Famicom pipelines (3), their shader-name mapping, and the keep file set (207
  files). Record a content hash for each kept file.
- **G3: reference baseline.** Run the zero-reference search (11c) on the
  unedited tree. Record the hits. Any hit outside the inventory means the
  inventory is incomplete. Update the inventory before editing.
- **G4: 1015 behavior (D13).** Before removing the 1015 branches, record the
  baseline results of `cfetch_timing_valid` for width 11 with version 1015 (valid
  today), width 11 with version 1016 and count 0 (valid), and width 10 (invalid).
  Add the negative test that a width-11 version-1015 texture is invalid after
  removal. Record it as the expected new behavior.
- **G5: `-send` consumer tests (D14).** Before deleting L10 and L11, classify
  each case in `test_consumer_presentation.py` (403-909),
  `test_shader_compilation_presets.py` (156-307), `test_retroarch_harness.py`
  (144-145) and `test_consumer_deskew_clamp.py` (516). A case that compared the
  `-send` pipeline with the base is redundant and is retired. A case that tests
  the base is re-pointed to `disp/crt-cv-sd.json`. Record the classification and
  baseline results.

### 11b. Graph confirmation after each removal step

After every deletion or edit step:

- The production input-reachable graph is unchanged from G2, except for the
  intended D14 effect. Before D14 there are 27 input-reachable pipelines. After
  D14 there are 26, because `disp/crt-cv-sd-send.json` loses its only consumers.
  The shader-name mapping of every other pipeline is unchanged. Only
  `sys/pce-cv.json` and `sys/pce-cv-iq.json` may leave the unreferenced set.
- The Famicom graph is unchanged: the same three pipelines and shader names.
- The keep file set is the G2 set minus exactly the files deleted in that step.
  Each content change in a kept file must be listed in the step's notes.
- Include resolution: zero unresolved `#include` in `shaders/**` for the
  graphs above. Deleted names have zero references across includes, symbol
  uses, presets, scripts and tests.
- Pre-existing unreached files (24) and zero-use symbols (104 in section 3d,
  plus the 18 orphaned ones, which are removed) are unchanged. Any change to
  them is reported as a separate item.

### 11c. Post-edit zero-reference gate (before any rebuild)

After source deletion and edits, and before `build.py` runs:

- Search every removed path (section 2 and sections 1 L1-L11) and every removed
  symbol (sections 3a-3c, 3e, and the renamed names in section 9) across
  `shaders/`, `presetdata/`, `scripts/`, `tests/`, `tools/`, `build.py`,
  `build-trim.py`, `config/`, `share/`, `README.md`, `CONTRIBUTING.md` and the
  contributor-facing and live contract docs in section 7. Exclude `__pycache__`.
- Expected: zero hits, except the historical documents allowed by D11.
- Any hit stops Step 3. Update this inventory and repeat G3 before rebuilding.
  This check catches an incomplete inventory before stale artifacts are built.

### 11d. Rebuild and package gate

1. `python build.py --lint-shaders --strict-structure` (clears `out/` and rebuilds it).
2. `python build-trim.py` (clears `out-trim/` and copies from `out/`).
3. Run the package gate P1–P11 (section 8c) on both trees.

Do not run either build in a state where the post-edit gate (11c) has failed.

### 11e. Tests and checks

- Shader lint: `python scripts/lint_shaders.py --strict-structure`.
- Python tests for the affected areas: `test_build`, `test_shader_compilation_presets`,
  `test_generators`, `test_contract_fetch_api`, `test_retroarch_harness`, and
  the consumer tests that changed. Use the commands in `CONTRIBUTING.md`, and
  record the exact text.
- Single-shader compilation for the new reader and any edited shader, through
  the single-shader harness. Preset compilation for the integration checks.
- GPU: Vulkan on stable and nightly, and D3D12 on Windows, as the changed
  shaders require. Record which backends were available. A missing backend is
  a skip, not a pass.

### 11f. Evidence record per step

Each step's evidence record includes:

- Source revision: `HEAD` commit, and the list of changed files (or a clean state).
- Full and trimmed package tree hashes (P9), with file counts.
- Exact text of every build, lint, test and package-inspection command, with its
  exit status.
- Pass, fail or skip for each test and check, with the reason for any skip.
- GPU backends available at the time, with driver or adapter identity.
- The preserved historical comparison package: path, source revision (`9a0eeb2`
  per the Stage 3 evidence) and tree hash. It stays outside production.
- Unresolved blockers, each with an owner and a follow-up action. No decision
  blockers remain; any new blocker is assigned to the user or the implementer.

### 11g. Deletion order

1. Gates G0–G5 (section 11a).
2. L10 and L11 with the G5 test edits. Verify the graph (11b).
3. L9: the 1015 branches, width-guard rename (D15), and the G4 tests.
4. L1–L3: the PCE legacy pipelines and `frameh.slang`, with its parameter.
5. L2: the 15 `legacy-*` sources, `beam-frame.inc` and `display-ycc-frame.inc`,
   and the catalog and test edits in section 6.
6. L4–L7: the transport, after G1.
7. Section 3a symbols and the `contract_field` / `contract_pixel_clock` removals.
   Apply the D6 relabel and the D5 rename.
8. L8: generator cleanup list and the stale prototype.
9. Docs in section 7, after line review.
10. Section 11c, then 11d (rebuild and P1–P11), then 11e.

## 12. Findings

- No regression was found. Production inputs select no legacy shader, and no
  kept file depends on a removable file except as listed in section 2.
- Two package issues are not regressions: `out-trim/` is stale (section 8b), and
  `out/` still ships dead legacy sources and the `-send` presets. The Step 3
  rebuild fixes all of them.
- The D9 caller check (G0) found that one approved candidate described the wrong
  thing. It was revised, and the revision is recorded in section 9b.
- D12 closes the transport coverage gap: each method is classified under G1 before
  the transport set is retired.
- D13 has no value change at the minimum-width guard, but a width-11 texture with
  version 1015 becomes invalid. G4 records that as intended behavior.
- D14 orphans one pipeline (`disp/crt-cv-sd-send.json`), changes four packaged
  presets, and touches several test case filters. G5 covers those tests.
- This analysis is static. Tests were not run. The graph claims come from the
  rules in the method section; Step 3 must confirm them with a build.
