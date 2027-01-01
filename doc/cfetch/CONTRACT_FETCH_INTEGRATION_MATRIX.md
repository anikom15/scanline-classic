# Contract Fetch Consumer and Integration-Test Matrix

> **Superseded routes:** the `-send` preset routes and
> `disp/crt-cv-sd-send.json` named below were removed in Stage 5. Commands and
> rows that use them record the Stage 4 comparison and cannot be rerun on the
> current tree.
>
> **Superseded by clamp simplification:** the Y/C routes no longer alias the
> input `ClampInput` (see the "Display-family implementation update" paragraph);
> `display-clamp-yc` is removed and `display-clamp-ybr` clamps all of Y, B-Y and
> R-Y; `display-yc-sharpen-amp` now follows that clamp; `rgb-sd` uses
> `send-display-clamp-setup`; `sys-clamp` is removed. The current order is in
> `presetdata/pipelines/disp/`.

The [plan](CONTRACT_FETCH_MIGRATION_PLAN.md) owns gates; the
[dependency map](CONTRACT_FETCH_DEPENDENCY_MAP.md) owns exact consumer data,
helper/stage changes, aliases and allocations. This matrix owns source routes,
valid domains and validation assignments. Stage 2 mapping is complete. The
final Stage 3 completion status is summarized below; the route rows remain the
source assignment for applicable validation.

## Send pipeline placement

Preset `pipelines` references list all send pipelines before the pipeline that
contains `FrameH`. Send pipelines live under `presetdata/pipelines/send/` and
may be split into `sys`, `disp`, or other domain groups. Their outputs are
named sideband data fetched by downstream consumers; they do not replace the
image signal. Order sends by their data dependencies, not by consumer proximity.
Send routes use `frameh-fetch.slang`, which reads the `Timing` alias; legacy
routes retain the independent `frameh.slang`. `FrameH` reads the original image
through `Original`.

The source-route rows below describe image consumers and validation routes,
not insertion points for send passes. For each route, record which pre-`FrameH`
send pipeline produces each named payload and which downstream consumer fetches
it. Do not query a future image pass's `*Size` semantic from a pre-`FrameH` send;
some backends reject it as non-causal. Keep the actual size with its image
consumer and limit sends to size-independent precomputation.

## Case and execution contract

- Include active timing/profile/send consumers and audit independent passes.
  Keep legacy paths as references, never candidates or invalid-send fallbacks.
- Pass the established tests and unit tests covering the entire contract fetch
  API. Audit existing coverage and add API unit tests for any gaps.
- During migration, preserve real Source/Original/feedback bindings, send
  lifetime, image sizes and scales. Run full RetroArch and librashader
  compilation tests on D3D12 and Vulkan. Matched legacy PNG spot comparisons
  on both backends are the graph integration tests, at central-10% mean-sRGB
  CIEDE2000 <= 1. The single additional source graph test checks non-built-in
  `sampler2D` symbols in generated presets against aliases, pass names and
  texture declarations; other graph or consumer-procedure regressions are
  out of scope.
- Record RetroArch and librashader compilation results and librashader
  comparison results for each backend separately, including supported
  stable/nightly RetroArch results.
- Use static `tests/share/pixmaps/` inputs, never runtime-generated images.
  Independent timing references come from `presetdata/timing-profiles.json`;
  exact discrete decisions and accepted [P64 limits](../p64/PSEUDO64_ACCEPTANCE.md)
  govern numerical assertions.
- Record profile/mode/scan, dimensions, UI/frontend/frame/subframe inputs,
  send/image formats, aliases, oracle, expected output and disposition.
  Invalid, skipped, unavailable and expected-failure cases are not passes.

## Stage 3 final verification

The final candidate package contains 401 files and matches the current `out/`
tree. Its package-tree SHA-256 is
`6074216902d8e8e990a499c8d48983204ec1ade4d698f052c926da4734a2f703`.
Applicable established tests, full RetroArch runtime compilation and matched
legacy comparisons pass for this snapshot. Exact commands, logs and the
reference package identity are in the [final evidence](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#final-stage-3-gate-current-candidate-snapshot).

| Matched preset group | Candidate presets | Result |
| --- | ---: | --- |
| MD, MD2 and related arcade/computer presets | 12 | All paired cases passed |
| Neo Geo | 5 | All paired cases passed |
| SFC and arcade NSS | 6 | All paired cases passed |
| PCE/PCEAV and PC-KD863G | 5 | All paired cases passed |
| PSX | 6 | All paired cases passed |
| Generic composite, RF, RGB and S-Video | 5 | All paired cases passed |
| **Total** | **39** | **805 D3D12 and 805 Vulkan cases passed** |

The complete established suite passed 372 tests across 42 units with no
failures or worker errors; one MSYS/Cygwin-only platform check was skipped.
RetroArch compilation passed 252 cases in total across stable, nightly,
D3D12 and Vulkan, with zero failures. Matched
comparisons use the central-10% mean-sRGB CIEDE2000 threshold of 1.0; maxima
were 0.018646 on D3D12 and 0.010396 on Vulkan. No intentional rendering
differences were recorded.

Famicom remains the intentional scope exception: no production input selects
a Famicom graph. Its standalone shader evidence remains applicable, and the
final production changes do not add or select such a graph; therefore it is
not one of the 39 paired production presets. The final run used the preserved
on-disk legacy package with its measured hash recorded in the evidence; that
hash differs from the older historical digest listed there.

## Valid catalog domain

Use each profile's `output_modes`, not menu Cartesian products or the mere
presence of interlaced rate data. Timing/FrameH payload cases cover all
41 valid profile/mode/scan pairs; family cases exercise applicable consumers.

| Profile | Valid modes | Scans | Exceptional descriptors |
| --- | --- | --- | --- |
| SFC | `ntsc`, `pal`, `palm`, `paln` | Progressive/interlaced | NTSC/PALM progressive odd line 259; PAL/PALN interlaced odd line 18 |
| PSX | `ntsc`, `pal` | Progressive/interlaced | None |
| Canonical | `ntsc`, `pal`, `palm`, `paln` | Progressive/interlaced | None |
| Mega Drive | `ntsc_256`, `ntsc_320`, `pal_256`, `pal_320`, `palm_256`, `palm_320`, `paln_256`, `paln_320` | Progressive/interlaced | None |
| Neo Geo | `mvs`, `aes`, `aes_pal` | Progressive only | None |
| PCE | `line262`, `line263` | Progressive only | None |

Parity is a per-case variant, not another mode/scan pair. Neo Geo/PCE have no
interlacing; duplicated Neo Geo catalog rates do not create supported modes.
Automatic selection/region remaps apply only where the pipeline supports them.
Profile 0 is unused, outside the valid domain, but must remain crash-safe.

## Source routes and migration pairs

Paths below are relative to `presetdata/pipelines/`. Legacy nodes identify
historical comparison routes; the production display graphs now select the
mapped fetch consumers in place.

| Legacy node -> candidate | Source routes |
| --- | --- |
| `legacy-sys-sync` -> `sys-sync` | `sys/pce-cv.json`, `sys/pce-cv-iq.json`, `sys/famicom-rgb.json`, `sys/famicom-yc.json`, `sys/famicom-rgb-ttl.json`, `sys/rgb-ttl.json`, `sys/rgb-vga.json`, `sys/rgb.json`, `sys/rgb-ybr-cv-iq.json`, `sys/rgb-ybr-cv.json`, `sys/rgb-ybr-yc.json`, `sys/rgb-yc-cv-iq.json`, `sys/rgb-yc-cv.json`, `sys/rgb-yc.json` |
| `legacy-noise-dac` -> `noise-dac` | `sys/pce-cv.json`, `sys/pce-cv-iq.json`, `sys/famicom-rgb.json`, `sys/famicom-yc.json`, `sys/rgb-vga.json`, `sys/rgb.json`, `sys/rgb-ybr-cv-iq.json`, `sys/rgb-ybr-cv.json`, `sys/rgb-ybr-yc.json`, `sys/rgb-yc-cv-iq.json`, `sys/rgb-yc-cv.json`, `sys/rgb-yc.json` |
| `legacy-noise-txrx-dsp` -> `noise-txrx-dsp` | `sys/pce-cv.json`, `sys/famicom-rgb.json`, `sys/famicom-yc.json`, `sys/rgb-ybr-cv-iq.json`, `sys/rgb-ybr-cv.json`, `sys/rgb-ybr-yc.json`, `sys/rgb-yc-cv-iq.json`, `sys/rgb-yc-cv.json`, `sys/rgb-yc.json`, `sys/rgb.json` |
| `legacy-noise-txrx-pixel` -> `noise-txrx-pixel` | `sys/rgb-vga.json` |
| `legacy-sys-bandlimit-cv` -> `sys-bandlimit-cv` | `sys/pce-cv.json`, `sys/pce-cv-iq.json` |
| `legacy-sys-ybr-yc3-pixel` -> `sys-ybr-yc3-pixel` | `sys/pce-cv.json`, `sys/pce-cv-iq.json` |
| `legacy-display-cv` -> `display-cv` | `disp/crt-cv-sd.json` |
| `legacy-display-clamp-yc` -> `display-clamp-yc` | `disp/crt-cv-sd.json`, `disp/crt-yc-sd.json` |
| `legacy-display-clamp-ybr` -> `display-clamp-ybr` | `disp/crt-cv-sd.json`, `disp/crt-yc-sd.json` |
| `legacy-display-yc-sharpen-amp` -> `display-yc-sharpen-amp` | `disp/crt-cv-sd.json`, `disp/crt-yc-sd.json` |
| `legacy-display-yc-demod` -> `display-yc-demod` | `disp/crt-cv-sd.json`, `disp/crt-yc-sd.json` |
| `legacy-display-ybr-filter` -> `display-ybr-filter` | `disp/crt-cv-sd.json`, `disp/crt-yc-sd.json` |
| `legacy-framev` -> `framev` | `disp/crt-cv-sd.json`, `disp/crt-yc-sd.json`, `disp/crt-rgb-sd.json`, `disp/crt-rgb-vga.json` |
| `legacy-phosphor-trichrome` -> `phosphor-trichrome` | Same four display graphs as FrameV |
| `legacy-beam` -> `beam` | `disp/crt-cv-sd.json`, `disp/crt-yc-sd.json`, `disp/crt-rgb-sd.json` |

Other active modern profile readers:

| Routes | Candidate consumers |
| --- | --- |
| `sys/famicom-rgb.json`, `sys/famicom-yc.json`, `sys/famicom-rgb-ttl.json` | `famicom-rgb`; noise-trace/bandlimit in first two; SystemComponentSetup for sys-ybr, plus sys-ybr/sys-ybr-yc/sys-yc-amp in YC |
| `sys/rgb-vga.json` | `noise-trace`, `sys-bandlimit-vga` |
| `sys/rgb.json`, `sys/rgb-ybr-cv-iq.json`, `sys/rgb-ybr-cv.json`, `sys/rgb-ybr-yc.json` | `noise-trace`, `sys-bandlimit`, `sys-ybr`, `sys-ybr-yc`; SystemComponentSetup for sys-ybr; sys-yc-amp also in YBR-YC |
| `sys/rgb-yc-cv-iq.json`, `sys/rgb-yc-cv.json`, `sys/rgb-yc.json` | `noise-trace`, `sys-bandlimit`, `sys-yc`, SystemYCFilterSetup, luma/chroma filters; sys-yc-amp also in YC |
| `sys/pce-cv-iq-send.json`, `sys/rgb-ybr-cv-iq.json`, `sys/rgb-yc-cv-iq.json` | `sys-cv-rf-iq`, `sys-iq-filter` with `SystemRFTransmitSetup`, `noise-txrx-iq`, `display-iq-filter`, `display-cv-rf-iq` |
| `disp/crt-rgb-sd.json` | `display-clamp-rgb`, `display-rgb-filter` |
| `disp/crt-rgb-vga.json` | `display-clamp-rgb-vga`, `display-rgb-vga-filter`, `beam-vga` |

The system setup routes select `send/sys/rgb.json`, `send/sys/rgb-yc.json`,
`send/sys/rgb-ybr.json`, or `send/sys/rgb-vga.json` only when their downstream
nodes consume those precomputations. RGB SD and VGA display routes select
`send/disp/rgb-sd.json` or `send/disp/rgb-vga.json`; the filter later fetches
`FilterSetup` by name while preserving the clamp output as `RGBFilterInput` and
binding its real size semantic. Reuse Timing from the preset's send phase; do
not select a second display-side `send-timing`.

Prototype: `sys/pce-cv-send.json` + `disp/crt-cv-sd-send.json`, selected by
consumer/professional `pce-cv-send.json` inputs, with
`send/sys/timing.json`, `send/sys/rgb.json`, and `send/disp/cv-sd.json` listed
before the system pipeline. The image routes preserve the FrameH -> system ->
Sum -> display order and fetch named send outputs without replacing image
inputs.

Display-family implementation update: existing CV, YC, RGB SD and VGA inputs
and display graphs select fetch consumers in place. CV system graphs alias
their final image `InputSignal`; `send/disp/cv-sd.json` supplies YC, clamp and
beam setups for CV and YC. YC aliases the input `ClampInput`.
`send/disp/rgb-sd.json` also supplies beam setup; VGA retains its existing
send. Both RGB paths preserve `RGBFilterInput`. Fetch-based FrameV, phosphor
and beam retain the image allocations and presentation options. The identified
package passes the 39-route matched comparison matrix and the selected
RetroArch compilation cases, including the documented PSX retries. Historical
packages provide independent comparison references outside production; see
[Stage 3 evidence](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#display-migration-in-place-and-verified)
for the snapshot and results.

The PCE RF candidate is `sys/pce-cv-iq-send.json` +
`disp/crt-cv-sd-send.json`, selected by consumer/professional `pce-rf-send.json`
inputs. It uses `send/sys/rgb-bandlimit.json` instead of the combined DSP-noise
setup because this graph uses IQ noise; the terminal converted CV pass is
aliased `InputSignal` for the display consumer. The production PCE RF inputs
now select the same sends and migrated system pipeline. All RF routes select
the transmit send, and the non-RF routes omit
it. The historical pre-fetch revision provides an independent RF comparison
reference.

See [Stage 3 evidence](CONTRACT_FETCH_MIGRATION_EVIDENCE.md) for RF and PCE
troubleshooting, exact commands, results and limitations.

Inactive source-only readers `agc`, `display-ypbpr`, `famicom-special` and
`sys-clamp` have no current pipeline node and are excluded. Famicom graphs
select `famicom-rgb`; standalone exact-gate tests do not validate those graphs.
No production input directly selects Famicom; record any limitation in
applicable legacy comparison evidence rather than treating standalone gate
tests as graph comparisons.

The initial texel-static change reached 25 of the 39 pairs. The subsequent
Kaiser window change reaches all 39 through their SD RGB, VGA RGB or YBR
display setup. Rows 4, 10 and 30 have focused compilation and matched render
results against the previous package. Earlier comparisons retain their
original snapshot attribution. See the
[Kaiser update and validation record](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#kaiser-window-and-rf-audit-follow-up).

## Contract fetch API unit coverage

The inventory covers all 80 public functions in the nine `cfetch-*.inc`
includes. Each row combines the prefix and listed suffixes to identify the
entry points exercised by the corresponding methods in
[`test_contract_fetch_api.py`](../../tests/test_contract_fetch_api.py).

| Include | Prefix | Public function suffixes | Unit tests |
| --- | --- | --- | --- |
| Timing | `cfetch_timing_` | `valid`, `exception_offset`, `famicom_available`, `frameh_state` | `test_timing_valid_boundaries`, `test_exception_offsets_and_famicom_capacity`, `test_frameh_state_composition` |
| Timing | `cfetch_timing_` | `version`, `header`, `frame_geometry`, `frame_storage`, `active_placement`, `raster_pattern`, `exception_layout`, `sync_dimensions`, `clamp_porch_end`, `beam_active_top`, `yc_signal`, `sample_geometry`, `working_width`, `output_width`, `output_sample_rate`, `working_geometry`, `horizontal_frequency`, `field_rates` | `test_timing_fixed_records` |
| Timing | `cfetch_timing_` | `raster_exception`, `exception_count`, `exception`, `famicom_state` | `test_timing_exception_records`, `test_timing_famicom_state` |
| System setup | `cfetch_system_setup_` | `valid`, `sd_bandlimit_valid`, `vga_bandlimit_valid`, `noise_valid`, `bandlimit`, `bandlimit_vga`, `filter_type`, `noise_max_lod` | `test_system_setup_variants` |
| System component setup | `cfetch_system_component_` | `setup_valid`, `filter_type`, `filter_design`, `filter_gain`, `filter_normalization`, `filter_tap` | `test_system_component_setup` |
| System YC filter setup | `cfetch_system_yc_` | `filter_setup_valid`, `filter_type`, `luma_filter_design`, `chroma_filter_design`, `chroma_filter_timing`, `trap_normalization`, `filter_tap` | `test_system_yc_filter_setup` |
| System RF transmit setup | `cfetch_system_rf_transmit_` | `header`, `design`, `weights_low`, `weights_high` | `test_system_rf_transmit_setup` |
| Display YC setup | `cfetch_display_setup_yc_` | `valid`, `cv_filter`, `cv_receiver`, `sharpen_filters`, `sharpen_params`, `decoder`, `y_filter`, `c_filter`, `cv_notch_normalization`, `cv_tap`, `sharpen_tap`, `ybr_tap` | `test_display_setup_yc` |
| Display beam setup | `cfetch_display_beam_setup` | `valid`, `BeamFrame` fields (`mask_aspect`, `output_width`, `presentation_height`, `reference_scale`, `field_height`, `active_center`). The output height is beam math (`beam_fitted_output_height`), not a contract accessor | `test_display_beam_setup` |
| Display clamp setup | `cfetch_display_clamp_setup_` | `valid`, `frame`, `dimensions`, `active`, `limits`, `pattern`, `raster`, `legacy_phase` | `test_display_clamp_setup` |
| Display RGB filter setup | `cfetch_display_rgb_filter_setup_` | `valid`, `design`, `delta`, `tap` | `test_display_rgb_filter_setup` |

Before this update, direct unit tests invoked only the four pure Timing
functions, the four RF transmit functions, and the four RGB filter functions.
The FrameH test checked a subset of returned fields and the RGB filter test
checked only tap zero. The existing timing texture transport and setup
integration tests exercised selected accessors through production payloads.
The new unit cases use controlled textures to check each return value directly.
See the [focused run](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#contract-fetch-api-unit-coverage)
for the tested revision, command, and result.

Timing-independent nodes remain in visual graphs without timing fetch tests:
color, bezel, crt-linear, crt-curve, mask; display-input-rgb/yc;
display-rgb-amp, limiter-rgb/yc; special-pce, sum-pce; sys-cv-amp, sys-rgb-amp.
They perform local image/color/signal work, not shared profile transport.
Preserve their image/scaling bindings if an upstream send displaces Source.

## Stage 2 closure and handoff checklist

- [x] All 36 active consumers, three producers and 14 independent nodes mapped.
- [x] Exact data/helper/stage/producer/image/allocation ownership recorded in
  the dependency map; native/DSP/IQ/requested-VGA domains remain distinct.
- [x] All 41 valid catalog pairs assigned; existing texture suite has 28 passes.
- [x] Source routes and historical assertions/oracles mapped for later work.
- [x] Adapter limitations and inactive-source exclusions explicit.
- [x] Post-migration compilation/rendering and legacy PNG comparisons assigned,
  distinct from Vulkan-only tests; no custom runner or new layout required.

Stage 3 implementation and verification are closed as summarized above.
Stage 4 reconciled all six applicable family rows and 39 paired preset
assignments against these routes; settings, fixtures, results and artifacts
are recorded in the [evidence record](CONTRACT_FETCH_MIGRATION_EVIDENCE.md#stage-4-evidence-reconciliation).
See the [plan](CONTRACT_FETCH_MIGRATION_PLAN.md#stage-4-compile-and-visually-verify)
for the completed exit criteria and separate Stage 5 work.
