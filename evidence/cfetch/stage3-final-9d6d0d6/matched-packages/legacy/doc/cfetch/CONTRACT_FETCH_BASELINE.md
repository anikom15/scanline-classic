# Contract Fetch Baseline Evidence

Supporting the [handoff discussion](CONTRACT_FETCH_MIGRATION_DISCUSSION.md)
and [migration plan](CONTRACT_FETCH_MIGRATION_PLAN.md).

## Stage 1 baseline preservation

### Revision and reproducible build

- Baseline revision: `91641dc047c2eae506f8357107f1f9f8768d0d38`
- Baseline build command: `python build.py`
- Result: build completed and generated 41 source-derived `.slangp` presets
  under `out/presets/`.
- Source-of-truth preservation: the baseline is represented by the source
  `presetdata/`, `shaders/`, `scripts/`, and submodule state at that revision.
  Generated `out/` is intentionally not source-edited or used as authority.
- The pinned source revision and build command are the starting point for
  reproduction; the exact build environment and dependencies still need to
  be recorded. Generated package output should be rebuilt rather than committed.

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

### Static image baseline

Static librashader inputs are available at
`tests/share/pixmaps/<system>/<mode>_<width>x<height>.png`, with 115 current
fixtures. Relevant coverage includes:

- SFC: NTSC/PAL/PALM/PALN progressive and interlaced sizes
- PSX: NTSC/PAL progressive and interlaced sizes
- MD: NTSC/PAL/PALM/PALN 256/320-pixel sizes
- Generic: NTSC/PAL/PALM/PALN sizes
- PCE: line262/line263 at 282/376/564 pixels wide
- Neo Geo: MVS/AES/AES-PAL

These are static image inputs rather than generated baseline visual captures.
The PCE consumer comparison below also retains matched output images; other
families still need paired captures.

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

The existing built consumer presets were compared on the librashader native
D3D12 backend, using their normal settings, the profile-specific static
fixtures, a 1920 x 1080 viewport, and the harness's automatic mode selection.
The checked-out source revision was `91641dc047c2eae506f8357107f1f9f8768d0d38`;
the generated output's full build provenance still needs verification.
With the required runtime DLL paths on `PATH`, the command was:

```powershell
python tests\harness\compile-retroarch.py --backend librashader --system pce --preset consumer\pceav-send.slangp --compare-preset consumer\pceav.slangp --driver d3d12
```

All six matched cases passed the center-spot CIEDE2000 <= 1 check:

| Input | line262 | line263 |
| --- | ---: | ---: |
| 282 x 242 | 0.002089 | 0.001762 |
| 376 x 242 | 0.002884 | 0.001999 |
| 564 x 242 | 0.003549 | 0.000995 |

Paired images, logs and full-precision comparison sidecars are retained under
`var/librashader-test-runs/run-4f8tmnp_/`. This is a D3D12 center-spot
comparison of the existing consumer presets, not full-image or temporal
equivalence, professional-preset coverage, or performance evidence.

