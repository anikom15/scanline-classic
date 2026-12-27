# Contract Fetch Source Inventory

Supporting the [handoff discussion](CONTRACT_FETCH_MIGRATION_DISCUSSION.md)
and [migration plan](CONTRACT_FETCH_MIGRATION_PLAN.md).

## Current reconciliation

This source inventory was reconciled at source revision
`9a0eeb2dc72f575136673b6c7f9e4365022bfb00`, after rebuilding the generated
packages:

- `python build.py`
- `python build-trim.py`
- `python scripts/lint_shaders.py --strict-structure`

The strict shader lint passed after checking 220 shader files. The full build
produced 41 preset graphs; 39 select at least one legacy shader and 2 use the
PCE send-prototype pipelines. The trimmed build retained 29 presets; 27 of
those generated graphs retain at least one legacy shader reference. These
counts establish inventory and package provenance for the checked-out source;
the retained legacy references are the baseline migration surface, not a pass
for production-cutover readiness.

Current submodule revisions recorded at this reconciliation:

- PresetGen: `c6e69606f4f3eded603e4626a11d82868b3b6f59`
- Librashader: `b530857b45d1193c6d5bbfb90e50371cd280964f`

## Scope snapshot

- Reviewed revision: `91641dc047c2eae506f8357107f1f9f8768d0d38`
- Source inventory: 41 input preset JSON files, 21 pipeline JSON files, and 58
  active shaders in `shaders/`.
- The worktree was clean at the start of the inventory.
- At the start of the inventory, no `out/` or `out-trim/` tree was present.
  The subsequent reconciliation above rebuilt and inventoried both trees at
  its recorded revision. The final package check remains a Stage 5 validation.

## Inventory method

The preset graph was traced by loading every JSON file under
`presetdata/input/`, following each input's `pipelines` entries, and reporting
the shader selected by every pipeline node. A shader is considered legacy if
its pipeline name starts with `legacy-`.

Findings:

- 39 of 41 input presets currently select at least one legacy shader.
- 2 of 41 input presets use the timing-send prototype paths:
  `consumer/pce-cv-send.json` and `professional/pce-cv-send.json`.
- 18 of 21 pipeline JSON files contain legacy selections.
- 15 distinct legacy shader names are shipped as source dependencies.
- `presetdata/pipelines/misc/post.json` is timing-independent; its `color` and
  `bezel` passes need no migration.
- The prototype pipeline pair `sys/pce-cv-send.json` and
  `disp/crt-cv-sd-send.json` has no `legacy-*` node. Its remaining migration
  owner is Stage 3, where the prototype must be reconciled with the final fetch
  contract.

## Legacy shader migration matrix

| Legacy shader | Caller family/pipeline nodes | Direct profile dependency | Migration owner |
| --- | --- | --- | --- |
| `legacy-sys-sync` | System sync in RGB, Y/C, Y/B/R, PCE, Famicom and TTL/VGA pipelines | Timing profile, raster, width, field and sync calculations | Stage 3: system/signal consumers |
| `legacy-noise-dac` | DAC noise in RGB, Y/C, Y/B/R, PCE and Famicom pipelines | Frame geometry, storage, raster and carrier calculations | Stage 3: system/signal consumers |
| `legacy-noise-txrx-dsp` | DSP-domain TX/RX noise in SD RGB/Y/C/Y/B/R, PCE, Famicom and S-Video graphs | Raster, frame width, storage and subcarrier calculations | Stage 3: system/signal consumers |
| `legacy-noise-txrx-pixel` | Pixel-domain TX/RX noise in VGA/RGB graphs | Raster, frame width, carrier and pixel-domain state | Stage 3: system/signal consumers |
| `legacy-sys-bandlimit-cv` | PCE composite system bandlimit | Pixel/working widths, rates, storage and filter geometry | Stage 3: system/signal consumers |
| `legacy-sys-ybr-yc3-pixel` | PCE Y/B/R to Y/C3 pixel conversion | Frame mode, raster, PAL, carrier, phase and pixel geometry | Stage 3: system/signal consumers |
| `legacy-display-cv` | Composite display prefilter | Raster, working rate, frame/storage fit and carrier | Stage 3: display consumers |
| `legacy-display-clamp-yc` | Y/C display clamp | Timing selection and clamp state | Stage 3: display clamp |
| `legacy-display-clamp-ybr` | Y/B/R display clamp | Timing selection and clamp state | Stage 3: display clamp |
| `legacy-display-yc-sharpen-amp` | Y/C sharpen/amplification | Timing/raster, working rate, storage and color lock | Stage 3: display filtering |
| `legacy-display-yc-demod` | Y/C demodulation | Raster, PAL, subcarrier phase, storage, carrier and scan geometry | Stage 3: display filtering |
| `legacy-display-ybr-filter` | Y/B/R display filter | Timing profile and source/output dimensions | Stage 3: display filtering |
| `legacy-framev` | SD RGB/CV/YC and VGA frame presentation | Frame/full height, interlace, field, field rate and subframes | Stage 3: presentation |
| `legacy-phosphor-trichrome` | Trichrome phosphor presentation | Subframe field rate and profile state | Stage 3: presentation |
| `legacy-beam` | Beam presentation for SD RGB/CV/YC | Beam frame timing/profile state | Stage 3: presentation; VGA uses `beam-vga` |

The legacy matrix is based on actual pipeline nodes, not filename-only
discovery. The 15 shaders cover the composite, S-Video, RGB, VGA, IQ, Famicom
and PC Engine graph families present in the source preset data.

## FrameH fallback and profile consumers

`frameh.slang` is a shared reusable producer/consumer rather than a legacy
shader merely by name. It has two modes:

- `TIMING_SEND_ENABLE > 0.5`: it reads the preceding `Timing` texture with
  `timing_send_read_frameh()` and remains the only send-aware FrameH path.
- `TIMING_SEND_ENABLE <= 0.5`: it computes a local state with
  `frameh_legacy_state()` from `TIMING_PROFILE`/`TIMING_MODE` and source
  dimensions.

This fallback is the FrameH owner for legacy presets. It must be retained until
the send contract and migration consumers are complete, but migration Stage 5
must remove it only after the production graph no longer needs it.

Modern send consumers include:

- `sys-sync.slang`
- `noise-dac.slang`
- `noise-txrx-dsp.slang`
- `sys-ybr-yc3-pixel.slang`
- `sys-bandlimit-cv.slang`
- `frameh.slang`
- `display-clamp-yc.slang` and `display-clamp-ybr.slang`
- `display-cv.slang`, `display-yc-demod.slang`,
  `display-yc-sharpen-amp.slang` and `display-ybr-filter.slang`
- `framev.slang`, `phosphor-trichrome.slang` and `beam.slang`

Additional modern shaders still calculate profile data directly and are
affected migration surfaces even though they do not currently have legacy
names. Representative examples include:

- System processing: `sys-ybr.slang`, `sys-ybr-yc.slang`, `sys-yc.slang`,
  `sys-yc-luma-filter.slang`, `sys-yc-chroma-filter.slang`,
  `sys-bandlimit.slang`, `sys-bandlimit-vga.slang`, `sys-iq-filter.slang`,
  `noise-trace.slang`, `noise-txrx-pixel.slang`, `noise-txrx-iq.slang`,
  `display-rgb-filter.slang`, `display-rgb-vga-filter.slang`,
  `display-iq-filter.slang`, `display-ypbpr.slang`,
  `display-cv-rf-iq.slang`, and clamp/YC/RGB variants.
- `send-timing.slang` selects profiles as the producer;
  `send-system-setup.slang` consumes `Timing` rather than selecting a profile.
- Timing-independent/shared presentation paths should be decided per consumer;
  profile-looking shaders such as `framev`, `phosphor-trichrome`, `beam`,
  mask, curve, and post passes are not automatically in scope just because they
  have timing-adjacent uniforms.

The complete source-level list of shaders that call `timing_profile_select()`
at the inventoried revision is:

- `agc.slang`, `beam-vga.slang`, `display-clamp-rgb-vga.slang`,
  `display-clamp-rgb.slang`, `display-cv-rf-iq.slang`,
  `display-iq-filter.slang`, `display-rgb-filter.slang`,
  `display-rgb-vga-filter.slang`, `display-ypbpr.slang`, `famicom-rgb.slang`,
  `famicom-special.slang`, `frameh.slang`.
- `legacy-beam.slang`, `legacy-display-clamp-ybr.slang`,
  `legacy-display-clamp-yc.slang`, `legacy-display-cv.slang`,
  `legacy-display-ybr-filter.slang`, `legacy-display-yc-demod.slang`,
  `legacy-display-yc-sharpen-amp.slang`, `legacy-framev.slang`,
  `legacy-noise-dac.slang`, `legacy-noise-txrx-dsp.slang`,
  `legacy-noise-txrx-pixel.slang`, `legacy-phosphor-trichrome.slang`,
  `legacy-sys-bandlimit-cv.slang`, `legacy-sys-sync.slang`,
  `legacy-sys-ybr-yc3-pixel.slang`.
- `noise-trace.slang`, `noise-txrx-iq.slang`, `noise-txrx-pixel.slang`,
  `send-timing.slang`, `sys-bandlimit-vga.slang`, `sys-bandlimit.slang`,
  `sys-clamp.slang`, `sys-cv-rf-iq.slang`, `sys-iq-filter.slang`,
  `sys-ybr-yc.slang`, `sys-ybr.slang`, `sys-yc-amp.slang`,
  `sys-yc-chroma-filter.slang`, `sys-yc-luma-filter.slang`, `sys-yc.slang`.

This is the direct-profile baseline. It is broader than the 15 legacy shader
names because modern timing-independent or mixed-purpose shaders may compute
selection values for local decisions. Stage 2/3 migration must preserve profile
selection in its producer and remove direct consumer lookup only where the
producer send supplies the required state.

## Pipeline and preset-family coverage

The legacy pipeline families are:

- Composite and CV SD display:
  `disp/crt-cv-sd.json`
- YC SD display:
  `disp/crt-yc-sd.json`
- RGB SD display:
  `disp/crt-rgb-sd.json`
- RGB VGA display:
  `disp/crt-rgb-vga.json`
- RGB, YC, YB/R-CV, YB/R-YC and mixed IQ system graphs:
  `sys/rgb*.json`, `sys/rgb-ybr*.json`, `sys/rgb-yc*.json`
- Famicom RGB/YC and TTL sync graphs:
  `sys/famicom-rgb.json`, `sys/famicom-yc.json`,
  `sys/famicom-rgb-ttl.json`
- PC Engine CV and CV-IQ graphs:
  `sys/pce-cv.json`, `sys/pce-cv-iq.json`
- VGA/RGB and TTL:
  `sys/rgb-vga.json`, `sys/rgb-ttl.json`

The prototype-only graphs are:

- `consumer/pce-cv-send.json`
- `professional/pce-cv-send.json`
- `sys/pce-cv-send.json`
- `disp/crt-cv-sd-send.json`

Preset input categories with legacy graphs include arcade, computer, consumer,
HDTV, and professional. This covers at least the requested composite,
S-Video, RGB, VGA, IQ, Famicom and PC Engine families. The source inventory
does not contain a standalone Famicom preset input JSON; Famicom paths appear
through system pipeline data and should be treated as migration families,
with representative inputs identified in Stage 1 baseline work before Stage 3.

