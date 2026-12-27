# Contract Fetch Baseline Evidence

Supporting the [handoff discussion](CONTRACT_FETCH_MIGRATION_DISCUSSION.md)
and [migration plan](CONTRACT_FETCH_MIGRATION_PLAN.md).

## Stage 1 baseline preservation

### Current reconciliation

- Reconciled source revision: `9a0eeb2dc72f575136673b6c7f9e4365022bfb00`
- PresetGen submodule: `c6e69606f4f3eded603e4626a11d82868b3b6f59`
- Librashader submodule: `b530857b45d1193c6d5bbfb90e50371cd280964f`
- Build environment: Windows 10 Pro, 64-bit, Python 3.14.11
- Vulkan SDK: 1.4.370.0
- Reproducible source baseline: `presetdata/`, `shaders/`, `scripts/`, and
  submodule state at the reconciled revision
- Generated package paths are rebuild products, not source baseline files:
  `out/` and `out-trim/`

Build commands used for the reconciliation:

```powershell
python build.py
python build-trim.py
python scripts/lint_shaders.py --strict-structure
```

The strict shader lint passed 220 files. The full build generated 41 presets;
the trimmed build retained 29 presets.

### Revision and reproducible build

- Baseline revision: `91641dc047c2eae506f8357107f1f9f8768d0d38`
- Baseline build command: `python build.py`
- Result: build completed and generated 41 source-derived `.slangp` presets
  under `out/presets/`.
- Source-of-truth preservation: the baseline is represented by the source
  `presetdata/`, `shaders/`, `scripts/`, and submodule state at that revision.
  Generated `out/` is intentionally not source-edited or used as authority.
- The pinned source revision and build command were the starting point for
  reproduction. The subsequent reconciliation records the environment above;
  remaining dependency and capture-environment details must be recorded for
  each later comparison. Generated output should be rebuilt, not committed.

### Representative preset baseline matrix

The build generated the following representative graphs:

| Preset | Family/coverage | Generated passes | Legacy nodes | Timing send |
| --- | --- | ---: | ---: | --- |
| `consumer/pceav.slangp` | PCE consumer composite | 29 | 14 | No |
| `professional/pceav.slangp` | PCE professional composite | 29 | 14 | No |
| `consumer/pceav-send.slangp` | PCE consumer send prototype | 32 | 0 | Yes |
| `professional/pceav-send.slangp` | PCE professional send prototype | 32 | 0 | Yes |
| `consumer/md.slangp` | MD consumer composite | 30 | 12 | No |
| `professional/md-rgb.slangp` | MD professional RGB | 22 | 6 | No |
| `professional/sfc_snes-composite.slangp` | SFC professional composite | 29 | 12 | No |
| `hdtv/psx-rgb.slangp` | PSX HDTV RGB | 22 | 6 | No |
| `computer/pckd863g.slangp` | PC/monitor VGA or TTL path | 17 | 3 | No |

The PCE professional and consumer baseline presets differ in display parameter
sets and otherwise share the PCE composite system graph. Their send-prototype
counterparts preserve the prototype outside the normal production PCE graph:

- `presetdata/input/consumer/pce-cv-send.json`
- `presetdata/input/professional/pce-cv-send.json`
- `presetdata/pipelines/sys/pce-cv-send.json`
- `presetdata/pipelines/disp/crt-cv-sd-send.json`

Additional source baseline families include RGB, S-Video, RF/IQ, VGA, arcade,
and HDTV. Famicom system pipelines exist in source but are not selected by a
current preset input. Identify representative S-Video, IQ and Famicom cases
and expand the matrix for any other uncovered consumer before comparison.

### Static inputs and visual baseline outputs

Static librashader inputs are available at
`tests/share/pixmaps/<system>/<mode>_<width>x<height>.png`, with 115 current
fixtures. Relevant coverage includes:

- SFC: NTSC/PAL/PALM/PALN progressive and interlaced sizes
- PSX: NTSC/PAL progressive and interlaced sizes
- MD: NTSC/PAL/PALM/PALN 256/320-pixel sizes
- Generic: NTSC/PAL/PALM/PALN sizes
- PCE: line262/line263 at 282/376/564 pixels wide
- Neo Geo: MVS/AES/AES-PAL

These are static inputs, not rendered baseline outputs. The image produced by
a current legacy test is itself a visual baseline and does not need to be
compared with itself. For example, the PCE runs below retain legacy reference
outputs alongside the separately tested send outputs. Compare a baseline with
the corresponding migrated output when that migration is ready; reproduce a
legacy output from the pinned source if the required capture is unavailable.

### Baseline compile evidence

The built source baseline was compiled with stable RetroArch Vulkan on the
configured local machine:

| Preset | Result |
| --- | --- |
| `consumer/pceav.slangp` | PASS |
| `professional/pceav.slangp` | PASS |
| `consumer/pceav-send.slangp` | PASS |
| `professional/pceav-send.slangp` | PASS |
| `consumer/md.slangp` | PASS |
| `professional/md-rgb.slangp` | PASS |
| `professional/sfc_snes-composite.slangp` | PASS |
| `hdtv/psx-rgb.slangp` | PASS |
| `computer/pckd863g.slangp` | PASS |

The harness logs are under `var/retroarch-test-logs/`. These passes establish
baseline compilation only. They do not establish visual equivalence or GPU
frame performance.

### Reconciled-revision representative compile evidence

The following stable RetroArch Vulkan compile checks were refreshed at source
revision `9a0eeb2dc72f575136673b6c7f9e4365022bfb00`:

| Preset | Family | Result | Harness log |
| --- | --- | --- | --- |
| `consumer/pceav.slangp` | PCE consumer composite | PASS | `var/retroarch-test-logs/run-yvw1_if7/0001-stable-vulkan.log` |
| `professional/pceav.slangp` | PCE professional composite | PASS | `var/retroarch-test-logs/run-fu87i1j1/0001-stable-vulkan.log` |
| `consumer/md.slangp` | MD consumer composite | PASS | `var/retroarch-test-logs/run-0wm6aw2j/0001-stable-vulkan.log` |
| `professional/sfc_snes-composite.slangp` | SFC composite | PASS | `var/retroarch-test-logs/run-l_uag6g1/0001-stable-vulkan.log` |
| `hdtv/psx-rgb.slangp` | PSX HDTV RGB | PASS | `var/retroarch-test-logs/run-r2iy8j3p/0001-stable-vulkan.log` |
| `computer/pckd863g.slangp` | VGA/TTL | PASS | `var/retroarch-test-logs/run-mpibybwi/0001-stable-vulkan.log` |

These compile checks establish source-graph and shader compilation coverage at
the reconciled revision. They do not establish image equivalence or GPU frame
timing.

### Stage 1 comparison case matrix

Common settings for librashader center-spot comparisons:

- Input: matching static PNG fixture for the candidate and reference
- Candidate/reference: identical preset settings except for the migrated or
  send/legacy graph under comparison
- Viewport: 1920 x 1080
- Backend: librashader native D3D12 for these visual baselines
- Frame: 1
- `TIMING_MODE`: 0 for automatic mode selection
- Region parameters: `REGION_SELECT_525=1`, `REGION_SELECT_625=1`
- FPS: profile field-rate average rounded to two decimals
- Metric: average encoded sRGB channels in the central 10% width and height;
  convert to CIELAB D65 and require CIEDE2000 <= 1
- Scope: center spot only; no full-image, temporal, live mode-change or
  performance claim

| Matrix entry | Family/modes | Coverage disposition |
| --- | --- | --- |
| Consumer PCE composite | line262/line263, 282/376/564 x 242 | Complete: 6 D3D12 PCE cases passed |
| Professional PCE composite | line262/line263, 282/376/564 x 242 | Complete: 6 D3D12 PCE cases passed |
| SFC composite/RGB/S-Video | NTSC/PAL/PALM/PALN progressive and interlaced fixtures | Planned for Stage 4; no matched migrated capture yet |
| PSX RGB/S-Video | NTSC/PAL progressive and interlaced fixtures | Planned for Stage 4; no matched migrated capture yet |
| MD composite/RGB | NTSC/PAL/PALM/PALN 256/320 fixtures | Planned for Stage 4; no matched migrated capture yet |
| Neo Geo | MVS/AES/AES-PAL fixtures | Planned for Stage 4; no matched migrated capture yet |
| Generic/VGA | NTSC/PAL/PALM/PALN and VGA/TTL representative presets | Planned for Stage 4; VGA row and parameter settings remain explicit work |
| IQ/RF | Representative IQ/RF chains | Planned for Stage 4; identify the S-Video/IQ/Famicom representative cases before comparison |
| Famicom | RGB/YC/TTL system pipelines | Planned for Stage 4; no current input preset directly selects Famicom pipelines |

The PCE matrix entries above have recorded paired images and sidecars. The
remaining matrix entries are planned migration comparisons, not missing
self-comparisons of baseline images. They must use identical settings and
static inputs, preserve existing precision acceptance where applicable, and
record any intentional difference or tolerance explicitly. Profile 0 is not a
migration case and must remain safe if exercised.

### GPU baseline evidence

The texture-backed Vulkan suite was run with
`SCANLINE_VULKAN_TESTS=1` using:

```powershell
python -m unittest discover -s tests -p 'test_vulkan_timing_texture.py' -v
```

All 12 tests passed in 23.729 seconds. This suite exercises the production
timing producer's fragment with test-provided vertex inputs, transport readers,
invalid versions/data, phase endpoints, PAL parity, width/descriptor transport,
deskew, and Famicom raster decisions. It does not execute the full production
pass or establish D3D12 behavior or production graph frame performance.

### PC Engine visual comparison

The current built PCE consumer and professional presets were compared on the
librashader native D3D12 backend, using normal preset settings,
profile-specific static fixtures, a 1920 x 1080 viewport, and automatic mode
selection. The runtime DLL paths for the documented MSYS2 toolchain were added
to `PATH`. The source revision was
`9a0eeb2dc72f575136673b6c7f9e4365022bfb00`.

Consumer command:

```powershell
python tests\harness\compile-retroarch.py --backend librashader --system pce --preset consumer\pceav-send.slangp --compare-preset consumer\pceav.slangp --driver d3d12
```

Professional command:

```powershell
python tests\harness\compile-retroarch.py --backend librashader --system pce --preset professional\pceav-send.slangp --compare-preset professional\pceav.slangp --driver d3d12
```

Both runs passed all six line262/line263 fixtures. Consumer maxima:

| Input | line262 | line263 |
| --- | ---: | ---: |
| 282 x 242 | 0.002089 | 0.001762 |
| 376 x 242 | 0.002884 | 0.001999 |
| 564 x 242 | 0.003549 | 0.000995 |

Professional maxima:

| Input | line262 | line263 |
| --- | ---: | ---: |
| 282 x 242 | 0.002232 | 0.001234 |
| 376 x 242 | 0.001755 | 0.001668 |
| 564 x 242 | 0.002089 | 0.001214 |

Paired images, logs and full-precision sidecars are retained under:

- Consumer: `var/librashader-test-runs/run-dfsenllr/`
- Professional: `var/librashader-test-runs/run-qsl_vq56/`

This is D3D12 center-spot evidence for the existing PCE send and legacy
baseline presets, not full-image or temporal equivalence, other-family visual
coverage, or performance evidence.

