# Contract Fetch Source Inventory

## Snapshot and provenance

This is historical Stage 1 source/package evidence, not current migration
progress. Use the [dependency map](CONTRACT_FETCH_DEPENDENCY_MAP.md) and
[source-route matrix](CONTRACT_FETCH_INTEGRATION_MATRIX.md) for Stage 3.
The [plan](CONTRACT_FETCH_MIGRATION_PLAN.md) owns gates;
the [baseline](CONTRACT_FETCH_BASELINE.md) owns revision/environment details.

Initial review: `91641dc047c2eae506f8357107f1f9f8768d0d38`, clean worktree,
no generated output. Reconciliation:
`9a0eeb2dc72f575136673b6c7f9e4365022bfb00`, after:

```powershell
python build.py
python build-trim.py
python scripts/lint_shaders.py --strict-structure
```

Shader lint passed 220 files. Rebuilt graphs establish package provenance,
not production-cutover readiness:

| Inventory | Count |
| --- | ---: |
| Input preset JSON files | 41 |
| Pipeline JSON files | 21 |
| Active shader source files at initial review | 58 |
| Full presets selecting legacy shaders | 39 of 41 |
| PCE prototype presets | 2 of 41 |
| Trimmed presets selecting legacy shaders | 27 of 29 |
| Pipelines containing legacy selections | 18 of 21 |
| Distinct legacy shader names | 15 |

## Inventory method and owners

Load every `presetdata/input/` JSON, follow its `pipelines` entries and report
each node's shader; classify names starting `legacy-`. This is graph-based,
not filename-only discovery. Inspect shader/shared includes for transitive
profile dependencies, not only direct selectors.

| Legacy shader | Caller family | Dependency / Stage 3 owner |
| --- | --- | --- |
| `legacy-sys-sync` | RGB/YC/YBR/PCE/Famicom/TTL/VGA | Raster, width, field and sync; system |
| `legacy-noise-dac` | RGB/YC/YBR/PCE/Famicom | Geometry, storage, raster/carrier; system |
| `legacy-noise-txrx-dsp` | SD RGB/YC/YBR/PCE/Famicom/S-Video | DSP geometry/raster/carrier; system |
| `legacy-noise-txrx-pixel` | VGA/RGB | Native geometry/raster/carrier; system |
| `legacy-sys-bandlimit-cv` | PCE composite | Width/rate/storage/filter; system |
| `legacy-sys-ybr-yc3-pixel` | PCE composite | Mode/raster/PAL/phase/native geometry; system |
| `legacy-display-cv` | CV SD | Raster/rate/storage/carrier; display |
| `legacy-display-clamp-yc` | CV/YC SD | Timing/clamp state; display |
| `legacy-display-clamp-ybr` | CV/YC SD | Timing/clamp state; display |
| `legacy-display-yc-sharpen-amp` | CV/YC SD | Raster/rate/storage/color lock; display |
| `legacy-display-yc-demod` | CV/YC SD | Raster/PAL/phase/storage/scan; display |
| `legacy-display-ybr-filter` | CV/YC SD | Timing/source/output dimensions; display |
| `legacy-framev` | SD/VGA | Height/interlace/field/subframes; presentation |
| `legacy-phosphor-trichrome` | SD/VGA | Field/subframe rates; presentation |
| `legacy-beam` | SD | Beam frame state; presentation (VGA uses `beam-vga`) |

Exact pipeline nodes and legacy-to-modern pairs are retained in the matrix.
The 15 legacy names cover composite, S-Video, RGB, VGA, IQ, Famicom and PCE;
modern profile readers make the migration surface broader than these names.

## FrameH and direct profile-reader baseline

At this snapshot, FrameH had a TIMING_SEND_ENABLE branch using
`timing_send_read_frameh()` and a local `frameh_legacy_state()` fallback.
Retain the baseline path for comparisons; production migration removes
dependence on it. Current Stage 2 fetch-reader changes are specified by the API.

The 42 direct `timing_profile_select()` source names at the inventoried revision:

- `agc`, `beam-vga`, `display-clamp-rgb-vga`, `display-clamp-rgb`,
  `display-cv-rf-iq`, `display-iq-filter`, `display-rgb-filter`,
  `display-rgb-vga-filter`, `display-ypbpr`, `famicom-rgb`,
  `famicom-special`, `frameh`.
- All 15 `legacy-*` names in the table above.
- `noise-trace`, `noise-txrx-iq`, `noise-txrx-pixel`, `send-timing`,
  `sys-bandlimit-vga`, `sys-bandlimit`, `sys-clamp`, `sys-cv-rf-iq`,
  `sys-iq-filter`, `sys-ybr-yc`, `sys-ybr`, `sys-yc-amp`,
  `sys-yc-chroma-filter`, `sys-yc-luma-filter`, `sys-yc`.

Included/unused profile functions alone are not dependencies. Timing remains
the profile-selecting producer. Active consumers replace direct lookup where
the send supplies state. Inactive `agc`, `display-ypbpr`, `famicom-special`
and `sys-clamp` are audited but excluded from current migration.

Existing send consumers included FrameH, sync/DAC/DSP noise, pixel YC3,
PCE bandlimit, CV/YC display/clamp/filter and FrameV/phosphor/beam.
The completed map now classifies 36 consumer targets, three producers and
14 timing-independent nodes after legacy-name replacement.

## Pipeline and preset families

| Family | Source pipeline routes |
| --- | --- |
| CV/YC SD display | `disp/crt-cv-sd.json`, `disp/crt-yc-sd.json` |
| RGB SD/VGA display | `disp/crt-rgb-sd.json`, `disp/crt-rgb-vga.json` |
| RGB/YC/YBR and mixed IQ | `sys/rgb*.json`, `sys/rgb-ybr*.json`, `sys/rgb-yc*.json` |
| Famicom RGB/YC/TTL | `sys/famicom-rgb.json`, `sys/famicom-yc.json`, `sys/famicom-rgb-ttl.json` |
| PCE CV/CV-IQ | `sys/pce-cv.json`, `sys/pce-cv-iq.json` |
| VGA/TTL | `sys/rgb-vga.json`, `sys/rgb-ttl.json` |
| Timing-independent post | `misc/post.json` (`color`, `bezel`) |

Prototype inputs are `consumer/pce-cv-send.json` and
`professional/pce-cv-send.json`; they select `sys/pce-cv-send.json` and
`disp/crt-cv-sd-send.json`, which contain no legacy nodes. Standardizing their
consumer API was Stage 3 work; see the plan for current status.

Legacy input categories include arcade, computer, consumer, HDTV and
professional. Famicom pipelines have no directly selecting preset input;
later tests use representative test-only graphs from the existing pipelines.
Do not add production presets merely to close that validation assignment.

Full/trimmed output must be rebuilt and rechecked at cutover. Historical
counts and zero-legacy prototype graphs do not establish release readiness.
