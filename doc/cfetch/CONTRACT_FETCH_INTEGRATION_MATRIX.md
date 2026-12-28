# Contract Fetch Consumer and Integration-Test Matrix

The [plan](CONTRACT_FETCH_MIGRATION_PLAN.md) owns gates; the
[dependency map](CONTRACT_FETCH_DEPENDENCY_MAP.md) owns exact consumer data,
helper/stage changes, aliases and allocations. This matrix owns source routes,
valid domains and validation assignments. Stage 2 mapping is complete;
rows below are not claims of completed Stage 3 migration or end-to-end tests.

## Case and execution contract

- Include active timing/profile/send consumers and audit independent passes.
  Keep legacy paths as references, never candidates or invalid-send fallbacks.
- Use existing Vulkan payload/accessor and focused production-procedure tests.
  Their adapters reconstruct some vertex state; do not claim native full-pass
  execution or build a custom real-pass runner.
- During migration, preserve real Source/Original/feedback bindings, send
  lifetime, image sizes and scales. After migration, rerun existing librashader
  compilation/rendering and matched legacy PNG comparisons. Together these
  suffice for production-graph checks at central-10% mean-sRGB CIEDE2000 <= 1.
- D3D12 needs compilation/visual checks only. Keep supported stable/nightly
  Vulkan compilation and Vulkan behavioral results distinct.
- Use static `tests/share/pixmaps/` inputs, never runtime-generated images.
  Independent timing references come from `presetdata/timing-profiles.json`;
  exact discrete decisions and accepted [P64 limits](../p64/PSEUDO64_ACCEPTANCE.md)
  govern numerical assertions.
- Record profile/mode/scan, dimensions, UI/frontend/frame/subframe inputs,
  send/image formats, aliases, oracle, expected output and disposition.
  Invalid, skipped, unavailable and expected-failure cases are not passes.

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

Paths below are relative to `presetdata/pipelines/`. The current legacy node
is the comparison reference; insert its mapped modern candidate at that node.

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
| `sys/pce-cv-iq.json`, `sys/rgb-ybr-cv-iq.json`, `sys/rgb-yc-cv-iq.json` | `sys-cv-rf-iq`, `sys-iq-filter`, `noise-txrx-iq`, `display-iq-filter`, `display-cv-rf-iq` |
| `disp/crt-rgb-sd.json` | `display-clamp-rgb`, `display-rgb-filter` |
| `disp/crt-rgb-vga.json` | `display-clamp-rgb-vga`, `display-rgb-vga-filter`, `beam-vga` |

Prototype: `sys/pce-cv-send.json` + `disp/crt-cv-sd-send.json`, selected by
consumer/professional `pce-cv-send.json` inputs. Preserve the actual bindings
through Timing -> FrameH -> system -> Sum -> SystemSetup -> remaining system
-> DisplaySetupYC -> display. Other routes add only required producers.

### Incremental RF render evidence

On the working tree based on `1810078`, after
`python build.py --lint-shaders --strict-structure` passed, the documented
MSYS2 runtime paths were prepended to `PATH` and these commands were run:

```powershell
python tests\harness\compile-retroarch.py --backend librashader --system md --preset professional\md-rf.slangp --driver d3d12 --driver vulkan
python tests\harness\compile-retroarch.py --backend librashader --system sfc --preset professional\sfc_snes-rf.slangp --driver d3d12 --driver vulkan
```

MD (`sys/rgb-yc-cv-iq.json`) failed 24/24 cases on each backend; SFC
(`sys/rgb-ybr-cv-iq.json`) failed 32/32 on each backend. All CLI processes
exited successfully and wrote PNGs, but every center spot failed the greater
than 1% luminance check. The runs used the harness's profile-specific static
fixtures, automatic timing selection and 1920x1080 output; case logs contain
the exact modes, sizes, FPS and overrides. Results are retained under
`var/librashader-test-runs/run-1txqs2t1/` (MD) and
`var/librashader-test-runs/run-70uwskjb/` (SFC). These failures are not
visual acceptance or matched comparisons; the migration work owns diagnosis
of the dark outputs.

### Current PCE composite check

With the same build and MSYS2 runtime paths, run the following for each of
`consumer\pceav.slangp`, `consumer\pceav-send.slangp`,
`professional\pceav.slangp` and `professional\pceav-send.slangp`:

```powershell
python tests\harness\compile-retroarch.py --backend librashader --system pce --preset <preset> --driver d3d12 --driver vulkan
```

Both legacy presets passed all six cases on each backend. Both send presets
failed all six cases on each backend before rendering with
`InvalidInputCount(1)` in vertex reflection. Individual CLI reflection
identified the new `send-display-clamp-setup` (pass 15) and
`send-display-beam-setup` (pass 27) shaders as exhibiting that error.
Consumer legacy/send logs are in `var/librashader-test-runs/run-c3aof6w6/`
and `var/librashader-test-runs/run-hvjeyvjj/`; professional legacy/send logs
are in `var/librashader-test-runs/run-rpvjqc10/` and
`var/librashader-test-runs/run-ew4c48ny/`. The prior prototype comparison is
historical evidence, not a pass for this revision.

Inactive source-only readers `agc`, `display-ypbpr`, `famicom-special` and
`sys-clamp` have no current pipeline node and are excluded. Famicom graphs
select `famicom-rgb`; standalone exact-gate tests do not validate those graphs.
No production input directly selects Famicom: assemble later test-only graphs
from existing Famicom pipelines, not fabricated profiles.

## Focused behavioral assignments

Use the dependency map's exact inputs and pure-helper rules; inspect the
transitive production includes when replacing profile calls. Attach assertions
to changed consumer procedures/output, not only isolated helper state.

| Consumer group | Required observations / oracle |
| --- | --- |
| FrameH | Both versions, state/fit, exceptions, malformed/short inputs and capacity; JSON-derived raster/geometry and unchanged Original binding |
| Sync/DAC | Sync/raster/noise decisions and allocation diagnostics; independent profile state |
| Pixel YC3/Famicom RGB | Raster remap, PAL/phase/active placement, palette/converted samples and fits; JSON/rational phase references |
| DSP/native/IQ noise | Native/DSP/IQ packed geometry, raster/line selection, LOD, carrier presence versus malformed state, frontend noise inputs and representative deterministic samples |
| Bandlimit/component/YC filters | Rate-dependent design, coefficients/taps, storage/fit/bypass and filtered samples; independent state plus retained legacy comparison |
| YC modulation/amplification | Raster/PAL alternation, phase/carrier, working widths/rates, color lock and representative signal samples |
| CV/YC/YBR display | Required setup selection, decoder/sharpen/filter state, remap/sample/tap positions, allocations/bypass and output; retained legacy comparisons |
| Clamps | Selected taps remain within accepted physical porch bounds; native/DSP guards, fit/bypass and output samples |
| CV/RF/IQ | Every applicable domain transition, packed lengths, filter alignment and allocation boundaries; independent geometry and existing precision limits |
| RGB SD/VGA | Fit/sample placement/filter output; VGA requested rates and adjacent fit boundaries against direct same-GPU production geometry |
| FrameV/phosphor/beam | Field/subframe choice/rate validity, geometry/active center, bypass/alpha and actual prior-frame/feedback bindings |

Exercise every distinct binding/allocation topology, or record equivalence.
Include automatic/explicit selection only where supported, parity/phase
endpoints where consumed, temporal field/subframe boundaries and both sides
of actual image-fit thresholds. Use rational/integer JSON references for
discrete decisions; direct same-GPU comparisons for sensitive FP32 geometry.
Do not require exhaustive redundant parameter products.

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
- [x] Source routes and named assertions/oracles assigned for later tests.
- [x] Adapter limitations and inactive-source exclusions explicit.
- [x] Post-migration compilation/rendering and legacy PNG comparisons assigned,
  distinct from Vulkan-only tests; no custom runner or new layout required.

Track each Stage 3 shader/preset's implementation, focused regression command/
result and generated-graph review against these routes. Record Stage 4 paired
render settings/results separately. Planned cases do not count as passing
evidence; closed static mapping does not claim migrated consumers are complete.
