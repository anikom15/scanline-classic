# Timing API Include and Compilation Plan

## Goal

Reduce the generated timing code that individual Slang passes must preprocess
and compile, while preserving timing behavior and the independent contract
getters. The broad `contract.inc` compatibility umbrella has been removed;
consumers include only the contract use cases they need.

The critical compilation target is `professional/md2-rf.slangp` on D3D12:
under 30 seconds. `consumer/pceav-send.slangp` is a secondary comparison case,
not a release gate. The under-10-second target in `TODO.md` is not critical for
this work.

## Findings

- Before the split, `scripts/generate_timing_profiles.py` emitted a
  `timing-profiles.inc` of 51.6 KB (about 1,911 lines), containing profile
  selection and per-mode lookup helpers for 23 timing modes. That generated
  aggregate and its source prototype have been removed.
- The generated `timing-presentation.inc` is 34.6 KB. Production RGB and YCC
  frame setup call `timing_profile_presentation_fits_maximum`; no production
  call site was found for the general
  `timing_profile_presentation_fits`/`timing_profile_line_range` path.
- The former `timing-profile-data.inc` was 30.9 KB and combined sample
  geometry, storage geometry, carrier/ratio data, and a 560-element field-rate
  lookup table. Its generated aggregate and source prototype have been removed.
- The generated `timing-raster-position.inc` is only 174 bytes, containing
  its generated guard. The generator currently sets `presentation_start` equal
  to `raster_start`, so the emitted section is empty.
- The removed `contract.inc` unconditionally included sample geometry,
  storage, and phase helpers. Its former consumers now include focused
  contract modules directly.
- The repository's existing RetroArch compilation harness supports individual
  preset/system selection, stable/nightly and driver selectors, and
  `--timings` sidecars. Its elapsed time includes RetroArch startup.
- A split is useful only if moved definitions are removed from the runtime
  monolith and production include paths stop reaching it. Emitting additional
  copies of the same functions does not reduce code visibility.
- The field-rate table is required by subframe field-rate lookup, not by every
  timing getter. It must not be pulled into the general timing contract.

## Work plan

### 1. Capture the before-change benchmark

Use the same machine, RetroArch stable/nightly binaries, D3D12 configuration,
core/content pairs, and build options for all before/after runs. Configure
`.vscode/retroarch.local.json` as described in `CONTRIBUTING.md`, then build
from the repository root:

```powershell
python build.py
```

Verify each selection without launching RetroArch:

```powershell
python tests/harness/compile-retroarch.py --system md --preset professional/md2-rf.slangp --release stable --release nightly --driver d3d12 --dry-run
python tests/harness/compile-retroarch.py --system pce --preset consumer/pceav-send.slangp --release stable --release nightly --driver d3d12 --dry-run
```

Run each benchmark command three times before making changes, and repeat the
same commands three times after implementation:

```powershell
python tests/harness/compile-retroarch.py --system md --preset professional/md2-rf.slangp --release stable --release nightly --driver d3d12 --timings
python tests/harness/compile-retroarch.py --system pce --preset consumer/pceav-send.slangp --release stable --release nightly --driver d3d12 --timings
```

Use the median elapsed time for each preset/release and retain the generated
logs and `.timings.json` sidecars under `var/retroarch-test-logs`. Do not run
benchmark cases concurrently. Use the `shader_start`, `rslc_complete`,
`hlsl_start`, and `audio_start` observations to understand where time changes;
the sidecars are marker observations, not exact per-shader compiler durations.
Report the harness elapsed value separately from any marker interval, and do
not describe the harness elapsed value as compiler-only time.

Repository measurements provide historical context, not a substitute for this
machine's baseline: `md2-rf` previously measured 79.22 seconds stable and
71.35 seconds nightly D3D12; `pceav-send` measured 39.10 and 32.92 seconds.
Those values include startup. See
[`PSEUDO64_STAGE4_COMPILATION.md`](p64/PSEUDO64_STAGE4_COMPILATION.md).

### Post-change measurements

The D3D12 benchmark matrix was run sequentially three times before and after
the integer-dispatch experiment. All cases passed. The <30 s gate is evaluated
on the prescribed three-run median; individual samples are retained below to
show run-to-run variance. Harness elapsed includes RetroArch startup and is not
compiler-only time. No paired pre-change measurement exists from this machine.

| Preset | Stable runs; median | Nightly runs; median |
| --- | --- | --- |
| `professional/md2-rf.slangp` | 28.645, 29.082, 30.175; **29.082 s** | 26.000, 26.205, 27.109; **26.205 s** |
| `consumer/pceav-send.slangp` | 17.628, 17.934, 21.282; **17.934 s** | 16.060, 16.256, 16.461; **16.256 s** |

The median gate passes for both critical `md2-rf` releases. One stable sample
was 30.175 s; the median remains below the target. Before the switch
experiment, the respective medians were 30.890, 28.034, 19.570, and 17.576 s
(stable/nightly `md2-rf`, then stable/nightly `pceav-send`). This sequential
comparison is evidence from the same setup, not a paired or randomized
benchmark. Final logs and timing sidecars are retained under `run-ua3m39s1`,
`run-ujicl28f`, `run-6pkhlbz6`, `run-nw53kyw_`, `run-9p4j3fcs`, and
`run-ulk8072l` in `var/retroarch-test-logs`; the initial logs are under
`run-s21ybmht`, `run-gnpcpbj4`, `run-96o54nlu`, `run-t3z339xk`,
`run-eusyzd9y`, and `run-m7pk5jx1`.

For final runs, median first `shader_start` to `audio_start` marker intervals
were 27.415 s (stable `md2-rf`) and 16.179 s (stable `pceav-send`). Nightly
first `shader_start` to last `rslc_complete` medians were 24.647 s and
14.621 s; first `shader_start` to `audio_start` medians were 24.856 s and
14.726 s. These marker intervals are not compiler-only durations.

An integer `switch` probe based on the repository's stock Slang pass structure
passed on stable/nightly RetroArch with Vulkan and D3D12. Its logs are in
`var/retroarch-test-logs/switch-probe-stock-a2e1885f`.

### 2. Split the generated timing API by consumer use

Refactor generator output into independently includable runtime modules,
keeping shared validation and catalog traversal in the generator. This must be
a subtractive partition, not additive code generation:

- Give every generated function, constant, and mutable declaration exactly one
  runtime module as its definition owner.
- Emit no generated `timing-profiles.inc` or `timing-profile-data.inc`
  aggregate, and keep each definition in exactly one runtime module.
- Do not retain source or runtime compatibility umbrellas. The Vulkan test
  harness may create temporary `timing-test-*` include adapters; those exist
  only in its cache and must never be copied into packaged output.

Use these consumer boundaries:

- **Selection:** region resolution and `timing_profile_select`, for passes
  that only select a profile/mode.
- **Raster and profile properties:** raster descriptors, active-area and
  per-mode timing-property helpers. Keep these out of selection-only passes.
- **Presentation fast path:** `timing_profile_presentation_fits_maximum`,
  used by production RGB/YCC frame setup.
- **Presentation general path:** `timing_profile_line_range` and
  `timing_profile_presentation_fits`, retained for explicit consumers and
  tests, but not included by the production fast-path users.
- **Profile data:** separate sample geometry, storage geometry, carrier/ratio,
  and field-rate lookup data so consumers do not import unrelated tables.
  Update `p64-profile.inc` and every other direct consumer of the old
  aggregate; do not leave a production path on any compatibility aggregate.

There must be exactly one raster-module output. Remove the empty
`timing-raster-position.inc` output, or retain that name instead of
`timing-raster.inc`; never emit the same section under both names.

Migrate every production root and shared include according to the functions it
actually calls. Audit every prior aggregate include site, not only the nine
shared includes listed below.
Produce and review an include-dependency matrix from each consumer to its
narrow modules. No production path that is intended to be narrow may
transitively include the legacy core or aggregate data include.

Update generated IDE declarations, generator tests, shader lint expectations,
build copy/exclusion lists, and documentation as one coherent change. Keep a
declaration-only IDE prototype for each generated runtime module, exclude
those prototypes from packaged output, and ensure legacy aggregate prototypes
only aggregate split prototypes rather than recursively including themselves.

### 3. Split the contract facade by use case

Replace the broad contract dependency with focused public include files and
keep each module's generated dependencies equally narrow:

- **`contract-timing.inc`:** line clocks, pixel/subcarrier clocks, frame
  dimensions and rates, horizontal frequency, and interlace status. It must
  not include the field-rate lookup table merely because that table is used by
  one other contract operation.
- **`contract-field-rate.inc`:** `contract_subframe_field_rate` and its
  generated field-rate table dependencies. Include this only at consumers that
  call the subframe-rate API.
- **`contract-storage-api.inc`:** profile storage length, packed width, and
  texture-fit checks. Keep its distinction from the existing low-level
  `contract-storage.inc` helpers clear.
- **`contract-sampling.inc`:** working/output sample widths and effective
  rates, using `sample-geometry.inc`.
- **`contract-phase.inc`:** initial subcarrier phase, using only the required
  phase/profile data. Field parity stays in `contract-timing.inc`; subframe
  field rate stays in `contract-field-rate.inc` so phase-only consumers do not
  inherit unrelated lookup data.

Do not retain `contract.inc` as a compatibility umbrella. Migrate its former
shared-include consumers to the narrow APIs they actually use:
`clamp.inc`, `display-rgb-filter.inc`, `beam-frame.inc`, `famicom-raster.inc`,
`frameh-state.inc`, `display-ycc-frame.inc`, `noise-frame.inc`, `rf-frame.inc`,
and `sys-yc-frame.inc`. Also audit direct contract calls in root shaders.
Resolve each module from actual `contract_*` calls, not from its file name.
Avoid cycles between contract API modules and their leaf helpers. In
particular, sample-only consumers must not gain the field-rate table through
`contract-timing.inc`, and phase-only consumers must not gain unrelated
sample/storage data.

### 4. Evaluate mode dispatch with GLSL `switch`

The Khronos [GLSL 4.50 specification](https://registry.khronos.org/OpenGL/specs/gl/GLSLangSpec.4.50.pdf)
includes `switch` as a core selection statement; the project's shaders declare
`#version 450`. This verifies language-level availability, not successful
compilation by every RetroArch release/backend.

The stock-structure integer `switch` probe passed on configured stable and
nightly RetroArch Vulkan and D3D12. Generated scalar property lookups with an
integer `mode` now use `switch (mode)`; this experiment reduced
`timing-properties.inc` from 36,634 to 32,084 bytes and improved all four
three-run D3D12 medians above. Float `profile_id` and `timing_mode` remain
unchanged: do not switch on them directly; preserve validation and only
consider integer conversion after finiteness, range, and integrality have been
established.

### 5. Validate behavior and measure the result

- Run focused generator tests, full Python unittest discovery, strict shader
  lint, and `python build.py`.
- Verify generated output is deterministic and that each consumer receives
  definitions exactly once with the expected include guards.
- Add generator/include-graph assertions that fail if moved definitions remain
  in the monolith, if generated modules duplicate definitions, or if a
  selection-only/sample-only/raster-only consumer reaches unrelated generated
  data. Assert that the field-rate table is present only on field-rate
  consumers and that there is only one raster module.
- Search the final repository for `contract.inc`, `timing-profiles.inc`, and
  `timing-profile-data.inc`; only stale-output cleanup and explicitly
  test-only adapter names may refer to them. No source or production shader
  may include a compatibility umbrella.
- Preserve profile-0, invalid-mode, invalid-input, and all catalog-mode
  behavior. Run existing timing/presentation regressions; add focused cases
  only for changed behavior or newly split include paths.
- Compile both benchmark presets on stable/nightly D3D12 after the change.
  Also compile the `switch` probe on stable/nightly Vulkan and D3D12.
- **Critical gate:** the three-run median for `professional/md2-rf.slangp`
  must be below 30 seconds for both stable and nightly D3D12 using the same
  harness elapsed metric as the baseline. Report each sample as well as the
  medians and marker observations.
- **Secondary, non-gating:** report the same before/after data for
  `consumer/pceav-send.slangp`.
- The under-10-second target is not a gate for this plan. Compilation success
  does not establish visual correctness or D3D12 numerical equivalence.

## Out of scope

- Changing timing-profile data, selection behavior, or shader output.
- Reworking timing arithmetic beyond dispatch/include changes justified by
  measurements.
- Treating a switch rewrite or smaller generated source as a performance win
  without backend compilation results.
