# Contract Fetch Baseline Evidence

> **Superseded routes:** the `-send` preset routes and
> `disp/crt-cv-sd-send.json` named below were removed in Stage 5. Commands and
> rows that use them record the Stage 4 comparison and cannot be rerun on the
> current tree.

The [plan](CONTRACT_FETCH_MIGRATION_PLAN.md) owns migration gates; this file
preserves historical reproduction and comparisons. The
[handoff](CONTRACT_FETCH_MIGRATION_DISCUSSION.md) records newer Stage 2 evidence.
Results below are not claims about later migrated revisions.

## Reproduction and package provenance

| Item | Recorded value |
| --- | --- |
| Initial baseline | `91641dc047c2eae506f8357107f1f9f8768d0d38` |
| Reconciled source | `9a0eeb2dc72f575136673b6c7f9e4365022bfb00` |
| PresetGen submodule | `c6e69606f4f3eded603e4626a11d82868b3b6f59` |
| Librashader submodule | `b530857b45d1193c6d5bbfb90e50371cd280964f` |
| Environment | Windows 10 Pro 64-bit, Python 3.14.11, Vulkan SDK 1.4.370.0 |
| Source baseline | `presetdata/`, `shaders/`, `scripts/` and pinned submodules |

Reconciliation commands:

```powershell
python build.py
python build-trim.py
python scripts/lint_shaders.py --strict-structure
```

Full build produced 41 presets; trimmed build retained 29; shader lint passed
220 files. The initial baseline full build also produced 41 presets.
`out/` and `out-trim/` are rebuild products, not source-edited baseline files.
Record dependency/capture environment anew for each migrated comparison.

| Representative preset | Family | Passes | Legacy nodes | Timing |
| --- | --- | ---: | ---: | --- |
| `consumer/pceav.slangp` | PCE composite | 29 | 14 | No |
| `professional/pceav.slangp` | PCE composite | 29 | 14 | No |
| `consumer/pceav-send.slangp` | PCE prototype | 32 | 0 | Yes |
| `professional/pceav-send.slangp` | PCE prototype | 32 | 0 | Yes |
| `consumer/md.slangp` | MD composite | 30 | 12 | No |
| `professional/md-rgb.slangp` | MD RGB | 22 | 6 | No |
| `professional/sfc_snes-composite.slangp` | SFC composite | 29 | 12 | No |
| `hdtv/psx-rgb.slangp` | PSX HDTV RGB | 22 | 6 | No |
| `computer/pckd863g.slangp` | VGA/TTL | 17 | 3 | No |

PCE consumer/professional presets share the system graph but differ in display
parameters. Their prototype inputs are consumer/professional `pce-cv-send.json`;
system/display routes are `sys/pce-cv-send.json`, `disp/crt-cv-sd-send.json`.
The [source matrix](CONTRACT_FETCH_INTEGRATION_MATRIX.md) owns other routes.

## Static inputs and baseline ownership

There were 115 static fixtures under
`tests/share/pixmaps/<system>/<mode>_<width>x<height>.png`:
SFC NTSC/PAL/PALM/PALN progressive/interlaced; PSX NTSC/PAL
progressive/interlaced; MD NTSC/PAL/PALM/PALN 256/320; Generic
NTSC/PAL/PALM/PALN; PCE line262/line263 at 282/376/564 width;
Neo Geo MVS/AES/AES-PAL. Neo Geo and PCE are progressive-only.

Static fixtures are inputs, not rendered baseline outputs. A legacy test's
rendered output is itself a baseline; it needs comparison only with a migrated
output. Preserve existing captures or rebuild the pinned legacy source outside
production when a required output is unavailable.

## Historical compilation and GPU evidence

All nine representative presets above passed stable RetroArch Vulkan baseline
compilation. Logs reside under `var/retroarch-test-logs/`.
Six representative checks were refreshed at the reconciled revision:

| Preset | Result | Log run (each `0001-stable-vulkan.log`) |
| --- | --- | --- |
| `consumer/pceav.slangp` | PASS | `run-yvw1_if7` |
| `professional/pceav.slangp` | PASS | `run-fu87i1j1` |
| `consumer/md.slangp` | PASS | `run-0wm6aw2j` |
| `professional/sfc_snes-composite.slangp` | PASS | `run-l_uag6g1` |
| `hdtv/psx-rgb.slangp` | PASS | `run-r2iy8j3p` |
| `computer/pckd863g.slangp` | PASS | `run-mpibybwi` |

These are compilation results, not image comparisons or GPU frame timings.
The historical texture suite command, with `SCANLINE_VULKAN_TESTS=1`:

```powershell
python -m unittest discover -s tests -p 'test_timing_texture_*.py' -v
```

**12 passed in 23.729 seconds**. It exercised the producer fragment with
test-provided vertex state, transport/invalid-state, phase/PAL, geometry,
deskew and Famicom decisions, not full native passes or D3D12 behavior.
The send inventory records a separate 12-test run in 13.729 seconds;
the handoff records the expanded 28-test Stage 2 suite.

## Accepted visual protocol and remaining comparisons

- Matched static input, settings, driver, FPS, overrides and output dimensions.
- Viewport 1920 x 1080; native librashader D3D12 and Vulkan; frame 1.
- TIMING_MODE=0; REGION_SELECT_525=1 and REGION_SELECT_625=1.
- FPS is the selected profile field-rate average rounded to two decimals.
- Average encoded sRGB channels in central 10% width/height, ignore alpha,
  convert mean colors to CIELAB D65; require unit-weight CIEDE2000 <= 1.
- Retain paired PNGs, logs, unrounded metric and settings. Apply existing
  precision acceptance and explicitly disposition intentional differences.

The matched legacy comparison is the graph integration test. Pass it on both
backends alongside the established tests, full RetroArch and librashader
compilation tests, and contract fetch API unit coverage. Spot/full-image/temporal
limitations are accepted; live RetroArch captures and stronger visual
comparisons are out of scope.
See [harness usage](../LIBRASHADER_COMPATIBILITY_TESTING.md).

| Family | Case assignment / disposition |
| --- | --- |
| Consumer/professional PCE composite | line262/line263, 282/376/564 x 242; six D3D12 cases each passed; Vulkan comparisons remain |
| SFC composite/RGB/S-Video | NTSC/PAL/PALM/PALN progressive/interlaced; migrated comparisons Stage 4 |
| PSX RGB/S-Video | NTSC/PAL progressive/interlaced; migrated comparisons Stage 4 |
| MD composite/RGB | NTSC/PAL/PALM/PALN 256/320; migrated comparisons Stage 4 |
| Neo Geo | MVS/AES/AES-PAL progressive; migrated comparisons Stage 4 |
| Generic/VGA | NTSC/PAL/PALM/PALN and VGA/TTL; choose representative presets/rates/settings before comparison |
| IQ/RF | Existing CV/IQ chains; select representative cases before comparison |
| Famicom | Existing RGB/YC/TTL pipelines; no production input directly selects them; use test-only graphs |

Non-PCE rows are later migration comparisons, not missing legacy
self-comparisons or Stage 2 design blockers. Profile 0 is not a migration case
but remains crash-safe. Record representative S-Video/IQ/Famicom/VGA settings
before collecting their Stage 4 outputs.

## PCE measured visual comparison

The standardized PCE system and display consumers use the 1016 fetch API.
Historical verification passed `python scripts/lint_shaders.py --strict-structure`,
`python build.py --lint-shaders --strict-structure`, and
`SCANLINE_VULKAN_TESTS=1 python -m unittest discover -s tests -p "test_*.py" -v`
(289 tests). The PCE send and legacy presets also passed all six
line262/line263 size/mode render cases on Vulkan and D3D12.

At the reconciled revision, normal PCE settings and matching static inputs
were rendered on native D3D12 with the documented MSYS2 runtime DLLs on PATH:

```powershell
python tests\harness\compile-retroarch.py --backend librashader --system pce --preset consumer\pceav-send.slangp --compare-preset consumer\pceav.slangp --driver d3d12
python tests\harness\compile-retroarch.py --backend librashader --system pce --preset professional\pceav-send.slangp --compare-preset professional\pceav.slangp --driver d3d12
```

Both commands passed all six cases. Recorded CIEDE2000:

| Input | Consumer line262 | Consumer line263 | Professional line262 | Professional line263 |
| --- | ---: | ---: | ---: | ---: |
| 282 x 242 | 0.002089 | 0.001762 | 0.002232 | 0.001234 |
| 376 x 242 | 0.002884 | 0.001999 | 0.001755 | 0.001668 |
| 564 x 242 | 0.003549 | 0.000995 | 0.002089 | 0.001214 |

Paired images/logs/full-precision sidecars:
consumer `var/librashader-test-runs/run-dfsenllr/`,
professional `var/librashader-test-runs/run-qsl_vq56/`.
These establish existing PCE spot equivalence, not other-family coverage,
full-image/temporal equivalence or performance. Rerun the same harness on
standardized/migrated presets rather than treating old results as current.
