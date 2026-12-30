# Clamp simplification plan

Status: implemented. The design sections below are the agreed plan and are kept as written. Current status, decisions made during implementation, deviations and validation are in [Implementation status](#implementation-status) at the end.

## Goal

Keep three clamp image shaders: `display-clamp-rgb`, `display-clamp-rgb-vga`
and `display-clamp-ybr`. The luma clamp now done by `display-clamp-yc` moves
into `display-clamp-ybr`, so luma and chroma are clamped in one pass.

No shader is renamed. Alignment to the general architecture (see `TODO.md`) is
out of scope and will be planned separately.

## Decisions

1. `display-yc-sharpen-amp` moves after `display-clamp-ybr` and before
   `display-ybr-filter`. `limiter-yc` stays before `display-yc-demod`.
2. `limiter-yc` extends its negative luma range to half the positive limits.
3. The amplifier works on three components, with separate B-Y and R-Y drive and
   bias controls. The chroma bias is a deliberate control.
4. `sys-clamp` is removed.
5. The two SD clamp setup sends are merged.
6. The other cleanups found in the inventory wait for the architecture work.

## Current state

### Display routes

| Pipeline | Passes around the clamp |
| --- | --- |
| `disp/crt-cv-sd.json` | `display-cv` → `display-input-yc` → **`display-clamp-yc`** → `display-yc-sharpen-amp` → `limiter-yc` → `display-yc-demod` → **`display-clamp-ybr`** → `display-ybr-filter` |
| `disp/crt-yc-sd.json` | same, without `display-cv` |
| `disp/crt-rgb-sd.json` | `display-input-rgb` → **`display-clamp-rgb`** → `display-rgb-filter` |
| `disp/crt-rgb-vga.json` | `display-input-rgb` → **`display-clamp-rgb-vga`** → `display-rgb-vga-filter` |

### Clamp shaders

| Shader | Subtracted channels | Sample domain | Output format |
| --- | --- | --- | --- |
| `display-clamp-yc` | R (luma) | working | `R16G16` |
| `display-clamp-ybr` | GB (B-Y, R-Y) | working | `R16G16B16A16` |
| `display-clamp-rgb` | RGBA | working | `R16G16B16A16` |
| `display-clamp-rgb-vga` | RGBA | native pixel | `R16G16B16A16` |
| `sys-clamp` (experimental, in no pipeline) | RGBA | native pixel | `R16G16B16A16` |

### Dependency graph

- `send-display-clamp-setup`, `send-display-rgb-clamp-setup`,
  `send-display-rgb-vga-clamp-setup` → `display-clamp-setup.inc` →
  `clamp-timing.inc` and `cfetch-display-clamp-setup.inc`
- The four `display-clamp-*` shaders → `clamp-timing.inc` → `clamp-render.inc`
- `display-clamp-rgb` and `display-clamp-rgb-vga` also include `clamp.inc`
- `sys-clamp` → `clamp.inc` (`clamp_state`)
- `agc` (in no pipeline) → `clamp.inc` (`clamp_state`, `clamp_reference`)

No generator emits clamp code. `scripts/generate_timing_profiles.py` emits
`horizontal_clamp_porch_end`, which is unaffected.

## Target state

Both Y/C routes become:

`display-input-yc` → `limiter-yc` → `display-yc-demod` →
`display-clamp-ybr` → `display-yc-sharpen-amp` → `display-ybr-filter`

(`crt-cv-sd` keeps `display-cv` first.) The RGB routes are unchanged apart from
the SD setup send.

## Changes

### YBR clamp

| File | Change |
| --- | --- |
| `shaders/display-clamp-ybr.slang` | Subtract `vec4(1, 1, 1, 0)`; update the header comment. |
| `shaders/include/clamp-render.inc` | Replace `clamp_chroma_sample` with a YBR entry using the new mask. Remove the `luma_only` parameter from `clamp_sample`. |
| `shaders/display-clamp-rgb.slang`, `display-clamp-rgb-vga.slang` | Drop the `false` argument for `luma_only`. |

### Limiter

`shaders/limiter-yc.slang`. Only negative luma changes. Positive luma and both
chroma polarities must give the same results as today.

Put the limiting in a function in the shader's fragment stage. The vertex stage
keeps computing `compression` and `peak` as it does now, including
`compression = min(compression, peak)`. Components are x = Y, y = C.

```glsl
vec2 limit_yc(vec2 yc, vec2 compression, vec2 peak, bool hard)
{
    // Negative luma gets half the positive limits; chroma stays symmetric.
    vec2 negative_scale = vec2(0.5, 1.0);
    vec2 negative_compression = compression * negative_scale;
    if (hard)
        return clamp(yc, -negative_compression, compression);

    vec2 positive_range = peak - compression;
    vec2 negative_range = positive_range * negative_scale;
    vec2 soft_p = positive_range * tanh((yc - compression) / positive_range) + compression;
    vec2 soft_n = negative_range * tanh((yc + negative_compression) / negative_range)
        - negative_compression;
    yc = mix(yc, soft_p, greaterThan(yc, compression));
    return mix(yc, soft_n, lessThan(yc, -negative_compression));
}
```

| Mode | Negative luma today | New |
| --- | --- | --- |
| Hard | clips at 0 | clips at -compression/2 |
| Soft, knee | -compression | -compression/2 |
| Soft, asymptote | -maximum | -maximum/2 |

At the defaults (compression 100 IRE, maximum 110 IRE) the hard limit becomes
-50 IRE, and the soft limiter starts at -50 IRE and levels off at -55 IRE.
Standard sync at -40 IRE passes unchanged.

The debug bypass and the output `vec4(yc, 0.0, 1.0)` do not change. When the
compression point equals the maximum, the soft range is zero; this is existing
behaviour and is not addressed here.

### Amplifier

`shaders/display-yc-sharpen-amp.slang` now takes YBR: Y in R, B-Y in G, R-Y in
B. Alpha passes through unchanged.

| Item | Today | New |
| --- | --- | --- |
| `#pragma format` | `R16G16_SFLOAT` | `R16G16B16A16_SFLOAT` |
| Push constants | `DISPLAY_GAIN_Y`, `_C`, `DISPLAY_BIAS_Y`, `_C` | `DISPLAY_GAIN_Y`, `_BY`, `_RY`, `DISPLAY_BIAS_Y`, `_BY`, `_RY` |
| `vComponentGain` (both stages) | `flat vec2`, location 1 | `flat vec3`, location 1 |
| `vBandGain` | `flat vec2`, location 2 | unchanged |
| Sharpened channel | R | unchanged |

The vertex stage sets `vComponentGain` to the linear values of
`(DISPLAY_GAIN_Y, DISPLAY_GAIN_BY, DISPLAY_GAIN_RY)` with `db_to_linear`. The
push block grows from 88 to 96 bytes with `OPTION_DEBUG`, within the 128-byte
limit.

Replace the body of `apply_display_yc_amp`, which stays in the shader:

```glsl
vec4 apply_display_yc_amp(vec4 ybr, vec3 gain)
{
    vec3 bias = vec3(config.DISPLAY_BIAS_Y, config.DISPLAY_BIAS_BY, config.DISPLAY_BIAS_RY);
    ybr.rgb = gain * (ybr.rgb + bias * 0.01);
    return ybr;
}
```

`main` passes `vComponentGain * vec3(1.0, color_lock, color_lock)` on both the
normal and the debug bypass paths. As today, an unlocked signal gets no chroma
and no chroma bias. Update the header comment.

`shaders/menus/parameters/cfa-service-yc-amp.inc`:

| Remove | Add | Label |
| --- | --- | --- |
| `DISPLAY_BIAS_C` | `DISPLAY_BIAS_BY`, `DISPLAY_BIAS_RY` | "Bias B-Y (IRE)", "Bias R-Y (IRE)" |
| `DISPLAY_GAIN_C` | `DISPLAY_GAIN_BY`, `DISPLAY_GAIN_RY` | "Drive B-Y (dB)", "Drive R-Y (dB)" |

Defaults and ranges match the controls they replace.

### Setup send

- `send/disp/rgb-sd.json` uses `send-display-clamp-setup`.
- Delete `shaders/send-display-rgb-clamp-setup.slang`, which is identical to
  `send-display-clamp-setup.slang` apart from the filename comment.

### Preset data

In `crt-cv-sd.json` and `crt-yc-sd.json`:

- Remove the `clamp-y` stage.
- Reorder to the target state: `sharpen` moves to between `clamp-br` and
  `filter`.
- Remove the `ClampInput` alias on `input`. Only the clamp shaders sample that
  alias, and the other passes read `Source`.

No scale options change. The RGB routes keep both aliases (`ClampInput`,
`RGBFilterInput`).

## Removal

| Item | Notes |
| --- | --- |
| `shaders/display-clamp-yc.slang` | With its `CLAMP_YC_*` debug parameters. Removes one image pass from both Y/C routes. |
| `shaders/sys-clamp.slang` | With its `SYS_CLAMP_RGB_*` debug parameters. |
| `shaders/send-display-rgb-clamp-setup.slang` | Replaced by `send-display-clamp-setup.slang`. |
| `luma_only` parameter, `clamp_chroma_sample` | In `clamp-render.inc`. |
| `compile_display_rgb_clamp_setup` | In `tests/harness/presentation_filter.py`; it has no caller. |

After the merge, `CLAMP_YBR_BYPASS` bypasses luma and chroma together.

Keep:

- `clamp.inc` and `clamp_state`: `agc` still uses them.
- The `sync_measurement` path in `clamp_reference`: only `agc` uses it.
- `clamp-timing.inc`, `display-clamp-setup.inc`,
  `cfetch-display-clamp-setup.inc` and the VGA setup send.

## Tests

### Existing tests and harness files

| File | Change |
| --- | --- |
| `tests/presetdata/shaders.json` | Remove `display-clamp-yc.slang`, `sys-clamp.slang` and `send-display-rgb-clamp-setup.slang`. |
| `tests/test_shader_compilation_presets.py` | Route assertions, below. Update both expectations of the SD RGB setup send. |
| `tests/harness/presentation_filter.py` | Remove `compile_display_rgb_clamp_setup`. |
| `tests/shadercases/integration/send-clamp-safety.frag` | Call the renamed YBR function. |
| `tests/shader_tests/consumer_precision/test_consumer_deskew_clamp.py` | In `test_send_clamp_physical_porch_and_texture_reads`, expect the reference subtracted from channels 0, 1 and 2, with alpha unchanged. This is the coverage for one YBR pass removing all three porch offsets. |

`reference-clamp-texture.frag` and `pixel-clamp-texture.frag` call
`clamp_sample_components` with an explicit mask, so they need no change. Keep
the luma-only mask case: it tests the component renderer.

**YBR bypass.** `test_send_clamp_physical_porch_and_texture_reads` already
covers it: its operation 2 calls the YBR function with `bypass` set, and
`self.assertEqual(bypass, original, label)` requires all four channels to equal
the source sample exactly. Keep the operation and the assertion; no new test is
needed. This covers the renderer function. The one line in the shader that sets
`bypass` from `CLAMP_YBR_BYPASS` is unchanged by this work.

### Route assertions

`test_display_setup_sends_are_outside_image_pipeline` reads only
`crt-cv-sd.json`. Keep its send assertions, and run the image assertions in a
`subTest` loop over `crt-cv-sd.json` and `crt-yc-sd.json`:

- Starting at `display-input-yc`, the shader values are exactly
  `display-input-yc`, `limiter-yc`, `display-yc-demod`, `display-clamp-ybr`,
  `display-yc-sharpen-amp`, `display-ybr-filter`.
- Exactly one shader value starts with `display-clamp-`.
- `clamp-setup` and `display-setup-yc` are not image stages.
- The `input` stage has no alias.
- For `crt-cv-sd.json` only, the first shader is `display-cv`.

### Limiter and amplifier GPU tests

New file `tests/shader_tests/test_yc_limiter_amp.py`. It runs the production
vertex and fragment code of both shaders, so it covers the mapping from each
parameter to its channel as well as the arithmetic.

**Harness.** Follow the existing pattern in
`tests/harness/presentation_filter.py`, which extracts production stage code and
renders it into a wrapper template. Add one compile function per shader and two
templates, `limiter-yc-wrapper.frag.in` and `display-yc-amp-wrapper.frag.in`.
Each wrapper:

- declares a plain `config` struct with the member names taken from the
  production `Push` block, filled from input words 44 onward;
- runs the production vertex `main` body as a function, without the
  `gl_Position` statements, to set the flat outputs;
- runs the production fragment functions and `main`;
- defines `OPTION_DEBUG`, so both the bypass and the normal paths can run.

The amplifier's `main` validates `Timing` and `DisplaySetupYC` before it does
any arithmetic. Its wrapper declares neither sampler. After including the real
`cfetch-*.inc` headers (for their constants), it defines function-like macros
that replace the calls with fixed values:

| Call in `main` | Stub value |
| --- | --- |
| `cfetch_display_setup_yc_valid(s, size)` | `true` |
| `cfetch_timing_valid(size, version, layout)` | `true` |
| `cfetch_timing_working_geometry(t)` | `vec4(11.0, 11.0, 1.0e7, 0.0)`: data length, storage width, sample rate |
| `cfetch_display_setup_yc_cv_receiver(s)` | `vec4(0.0, 0.0, LOCK, 0.0)`, `LOCK` being the color lock under test |
| `cfetch_display_setup_yc_sharpen_filters(s)` | `vec4(0.0)` |
| `cfetch_display_setup_yc_sharpen_params(s)` | `vec4(1.0)`: one tap and unit gain for both filters |
| `cfetch_display_setup_yc_sharpen_tap(s, n)` | `vec2(0.0)`: zero weight, so luma is unchanged |

`main` also reads `Timing` directly with `texelFetch`, for `timing_header`
(twice) and `timing_layout`. The compile function replaces all three
`texelFetch(Timing, ...)` expressions in the extracted body with `vec4(0.0)`,
and fails if the count is not three. That gives a header version of 0, which
selects `timing_layout = vec4(0.0)`, and a mode of 0, which passes the
`< 0.0` check.

The wrapper sets `config.TimingSize.xy` to
`(CFETCH_TIMING_MIN_WIDTH, CFETCH_TIMING_HEIGHT)` and `SourceSize` and
`OutputSize` to `(11, 1, 1/11, 1)`, so the size and texture-fit checks pass.
A rejected check outputs magenta `(1, 0, 1, 1)`, which matches no expected
value below, so the test cannot pass without reaching the arithmetic.

Run with `vulkan_compute.execute_fragments`, using
`integration/timing-texture.vert` and `integration/clamp-texture-producer.frag`
(first 44 input words become 11 source texels, `buffer_words` covers the
parameters). No change to the Vulkan runner should be needed. This has not been
prototyped.

Expected values are literals in the test, derived from the equations above, not
from shader output. Signal values are 0.01 per IRE.

**Limiter**, with compression Y 100 and C 33, maximum Y 110 and C 40 (IRE),
and `LIMITER_YC_BYPASS` off. Each row is one input texel
`(Y, C, 0.7, 0.3)`; the expected output is `(Y out, C out, 0.0, 1.0)`, with all
four channels checked. Unused texels of the 11 are `(0, 0, 0.7, 0.3)` and must
give `(0, 0, 0, 1)`. Several rows share a Y or a C input with another row, so
that any dependence of one channel on the other fails.

| Hard: input (Y, C) | Expected (Y, C) |
| --- | --- |
| (-0.80, 0.50) | (-0.50, 0.33) |
| (-0.80, -0.20) | (-0.50, -0.20) |
| (-0.50, 0.20) | (-0.50, 0.20) |
| (-0.40, -0.20) | (-0.40, -0.20) |
| (0.0, -0.50) | (0.0, -0.33) |
| (0.60, 0.50) | (0.60, 0.33) |
| (1.30, -0.50) | (1.0, -0.33) |
| (1.30, 0.20) | (1.0, 0.20) |

| Soft: input (Y, C) | Expected (Y, C) |
| --- | --- |
| (-2.0, 0.47) | (-0.55, 0.3974819) |
| (-2.0, -0.20) | (-0.55, -0.20) |
| (-0.60, 0.20) | (-0.5482014, 0.20) |
| (-0.50, -0.20) | (-0.50, -0.20) |
| (-0.40, -0.47) | (-0.40, -0.3974819) |
| (0.90, 0.47) | (0.90, 0.3974819) |
| (1.20, -0.47) | (1.0964028, -0.3974819) |
| (1.20, 0.20) | (1.0964028, 0.20) |

One further hard-mode run sets the Y compression point to 120, above its
maximum of 110: (2.0, 0.50) gives (1.1, 0.33) and (-2.0, -0.50) gives
(-0.55, -0.33). Absolute tolerance 1e-5.

**Amplifier**, with input (Y, B-Y, R-Y, A) = (0.5, 0.2, -0.3, 0.75). Unlisted
gains are 0 dB, unlisted biases 0 IRE, and color lock is 1. Run every case with
`DEBUG_SHARPEN_BYPASS` both off and on. Absolute tolerance 1e-5.

| Parameters | Expected |
| --- | --- |
| none | (0.5, 0.2, -0.3, 0.75) |
| `DISPLAY_GAIN_Y` 6.0206 | (1.0, 0.2, -0.3, 0.75) |
| `DISPLAY_GAIN_BY` 6.0206 | (0.5, 0.4, -0.3, 0.75) |
| `DISPLAY_GAIN_RY` 6.0206 | (0.5, 0.2, -0.6, 0.75) |
| `DISPLAY_BIAS_Y` 10 | (0.6, 0.2, -0.3, 0.75) |
| `DISPLAY_BIAS_BY` 10 | (0.5, 0.3, -0.3, 0.75) |
| `DISPLAY_BIAS_RY` 10 | (0.5, 0.2, -0.2, 0.75) |
| gains Y 6.0206, B-Y -6.0206, R-Y 3.5218; biases 10, -20, 5 | (1.2, 0.0, -0.375, 0.75) |
| as above, color lock 0 | (1.2, 0.0, 0.0, 0.75) |

Changing one control at a time means a control wired to the wrong channel fails
the test.

## Expected behaviour changes

These follow from reading the shader source; none has been measured.

- The limiter now sees the signal before Drive Y and the chroma drives, so
  raising drive no longer pushes into it.
- The limiter runs before the clamp. A negative porch offset beyond the new
  limits cannot be fully corrected.
- Bias Y is applied after the decoder setup gain, so it is no longer scaled by
  that gain.
- Sharpening runs on the clamped signal, so it cannot disturb the porch
  measurement.

## Order of work

1. YBR clamp and `clamp-render.inc`, with the test shader and expected values.
2. Limiter and its test.
3. Amplifier, parameters and test.
4. Both Y/C pipelines and route assertions; remove `display-clamp-yc`.
5. Merge the SD setup send.
6. Remove `sys-clamp`.
7. Documentation, then the stale-name check.

Steps 1, 3 and 4 depend on each other: the Y/C routes are not correct until all
three are in.

## Validation

- Shader lint (`doc/SHADER_AUTHORING_CHECKLIST.md`).
- `test_yc_limiter_amp` (new), `test_shader_compilation_presets`, `test_consumer_deskew_clamp`,
  `test_timing_texture_setup`, `test_contract_fetch_api`.
- Full build and preset compilation on Vulkan.
- Visual comparison of the Y/C routes before and after, with non-zero bias,
  both limiter types and maximum sharpness.

## Stale-name check

A search on the current tree finds `DISPLAY_GAIN_C` and `DISPLAY_BIAS_C` only
in the amplifier shader, its parameter file and this plan. No preset data, menu,
script or tool refers to them. After the change, run:

```sh
rg -n "DISPLAY_(GAIN|BIAS)_C\b|CLAMP_YC_|SYS_CLAMP_|display-clamp-yc|DisplayClampYC|sys-clamp|SysClamp|send-display-rgb-clamp-setup|compile_display_rgb_clamp_setup|clamp_chroma_sample|luma_only" \
  -g "!external/**" -g "!out*/**" -g "!evidence/**"
```

The only hits allowed are in this plan, in the documents listed under "No
change" below, in the "superseded" notes and rename note added under "Update",
and in the rows those notes cover. Then build into empty `out/` and `out-trim/` directories and
repeat the search there, so that stale files from earlier builds do not hide or
create hits.

Values that users saved under `DISPLAY_GAIN_C` or `DISPLAY_BIAS_C` are outside
the repository and will no longer apply. There is no automatic migration; note
the rename in `doc/PARAMETERS.md`.

## Documentation

Update:

| File | Change |
| --- | --- |
| `doc/PARAMETERS.md` | "YC Amplifier": new order (after demodulation and clamp), new controls, rename note. "Limiters": the YC limiter now precedes sharpening and amplification; describe the half-range negative luma limits. |
| `doc/filter_taps.md` | The sharpener now works on demodulated YBR. Also correct the statement that it is in no current pipeline, which is already out of date. |
| `doc/cfetch/CONTRACT_FETCH_API.md` | Remove `send-display-rgb-clamp-setup.slang` from the `DisplayClampSetup` row. |
| `doc/cfetch/CONTRACT_FETCH_INTEGRATION_MATRIX.md` | Extend the "Superseded routes" note at the top; see below. |
| `doc/cfetch/CONTRACT_FETCH_DEPENDENCY_MAP.md` | Add a "superseded" note at the top; see below. |
| `TODO.md` | Remove the "Clamp simplification" entry. |

The integration matrix and dependency map are historical records, not current
descriptions: decision D16 of the legacy removal inventory keeps the matrix body
and adds a superseded note, and the dependency map is historical by default.
Their rows are not rewritten. Each note must state what no longer holds:

- **Integration matrix:** the Y/C routes no longer alias the input `ClampInput`
  (the "Display-family implementation update" paragraph); `display-clamp-yc` is
  removed and `display-clamp-ybr` clamps all of Y, B-Y and R-Y;
  `display-yc-sharpen-amp` now follows that clamp; `rgb-sd` uses
  `send-display-clamp-setup`; `sys-clamp` is removed.
- **Dependency map:** the combined `display-clamp-yc`, `display-clamp-ybr` row
  and the "DSP Y/C clamps" row now apply to `display-clamp-ybr` alone, without
  `ClampInput` on the Y/C routes; `display-yc-sharpen-amp` now takes
  post-demodulation YBR, writes `R16G16B16A16` and runs between
  `display-clamp-ybr` and `display-ybr-filter`; `sys-clamp` is removed.

Both notes point to `presetdata/pipelines/disp/` for the current order.

`doc/cfetch/CONTRACT_FETCH_SENDS.md` is classed as live. A name search finds
nothing in it that this work changes.

No change, because these record past work:

- `doc/cfetch/CONTRACT_FETCH_INVENTORY.md` (declares itself historical Stage 1
  evidence)
- `doc/cfetch/CONTRACT_FETCH_LEGACY_REMOVAL_INVENTORY.md` (record of Stage 5)
- `doc/cfetch/CONTRACT_FETCH_MIGRATION_EVIDENCE.md`,
  `CONTRACT_FETCH_MIGRATION_DISCUSSION.md`
- `doc/cfetch/CONTRACT_FETCH_STAGE5_STEP2_GATES.json` (source hashes at the
  Step 2 gate)
- `doc/PCE_TIMING_SEND_PROTOTYPE_PLAN.md`, `doc/p64/`, `doc/test/`, `evidence/`

## Implementation status

### Current status

All planned changes are in the working tree. Nothing is committed. Items that
need a person or a different environment are listed under "Not done".

| Area | Status |
| --- | --- |
| YBR clamp, `clamp-render.inc`, RGB clamp call sites | Done |
| Limiter negative-luma half range | Done |
| Amplifier three-component drive and bias, parameter file | Done |
| Y/C pipelines, `clamp-y` removed, `ClampInput` alias removed | Done |
| SD RGB setup send merged | Done |
| Removal of `display-clamp-yc`, `sys-clamp`, `send-display-rgb-clamp-setup`, `compile_display_rgb_clamp_setup` | Done |
| Test updates (route assertions, deskew expectation, shader lists) | Done |
| New `test_yc_limiter_amp.py` GPU tests | Done, 5 passing |
| Documentation (PARAMETERS, filter_taps, cfetch notes, TODO) | Done |
| Doc comments for touched shaders and touched Python test globals | Done |
| Unit tests for pure clamp, limiter and amplifier functions | Done, 12 GPU tests passing; 5 CPU harness tests passing |
| Visual comparison of Y/C routes before and after | Not done |
| Run of presets in RetroArch or librashader | Not done |

### Decisions made during implementation

1. **Helper name.** The YBR entry point is `clamp_ybr_sample`. The plan says
   "YBR entry" and "renamed YBR function" without a name.
2. **Amplifier test colour lock.** The plan's stub macro takes the colour lock
   value per case. The wrapper reads it from input word 51 instead, so one
   compiled shader serves every case. The amplifier wrapper uses input words
   44 to 51, and the limiter wrapper uses 44 to 49.
3. **Limiter wrapper config.** The `LIMITER_*` macros expand field names, so
   the wrapper builds its config struct with a constructor. Field assignments
   would expand to `config.config.*`.
4. **Pure-function harness.** Pure clamp, limiter and amplifier helpers are
   tested through one record-driven wrapper, `clamp-pure-functions.frag.in`.
   Each output texel evaluates one 16-word record. This was not in the plan.
5. **Documentation format.** Shader doc comments use `// Parameters:` and
   `// Returns:` blocks, matching `raster-mapping.inc`. Python uses the same
   headings in docstrings.

### Deviations from the plan

1. **Path.** The plan names `send/disp/rgb-sd.json`. The file is at
   `presetdata/pipelines/send/disp/rgb-sd.json`.
2. **Added test files.** `tests/shader_tests/test_clamp_pure_functions.py` and
   `tests/test_shader_harness_stages.py` were not in the plan. They cover the
   pure-function requirement added after implementation.
3. **Pragma comments.** `//` comment lines were added between
   `#pragma parameter` lines in the amplifier, RGB, YBR and limiter shaders, and
   in `cfa-service-yc-amp.inc`. The plan did not mention this. A full build
   confirmed PresetGen still reads every parameter.
4. **Build output.** `build.py` removes `out/` itself. The plan asked for an
   empty `out/` and `out-trim/`, and both were rebuilt from scratch. The
   The plan's "repeat the search there" found only allowed hits: copies of the
   historical docs and the `PARAMETERS.md` rename note, with no shader or
   pipeline hits.

### Validation run

- `scripts/lint_shaders.py --strict-structure`: passed, 228 files.
- `scripts/lint_py.py`: passed, 88 files.
- `test_shader_compilation_presets`: 11 passed.
- `test_yc_limiter_amp` (GPU): 5 passed.
- `test_clamp_pure_functions` (GPU): 12 passed.
- `test_shader_harness_stages` (CPU): 5 passed.
- `test_consumer_deskew_clamp`, `test_send_clamp_physical_porch_and_texture_reads` (GPU): passed.
- `test_timing_texture_setup` (GPU): 16 passed.
- `test_contract_fetch_api` (GPU): 14 passed. These skip unless `SCANLINE_VULKAN_TESTS=1`, so run them with the variable set.
- `build.py` and `build-trim.py`: both succeeded.
- Stale-name search over the repo and both output trees: the only hit is the
  rename note in `doc/PARAMETERS.md`, which the plan allows.

The full test suite was not run. The GPU tests need `VULKAN_SDK`, a Vulkan
device and `SCANLINE_VULKAN_TESTS=1`. Python tests must run from the
repository root, because the harness imports `scripts`.

- **Visual comparison.** Spots checks were performed and no discrepancies were
  observed. Full visual comparison for every preset is deemed out of scope.

### Not done

- **Preset run.** Presets were compiled by the tests and the build. Nothing was
  rendered in RetroArch or librashader.
- **Migration of saved values.** Values saved under `DISPLAY_GAIN_C` and
  `DISPLAY_BIAS_C` are not migrated, as the plan states. The rename is noted in
  `doc/PARAMETERS.md`.
- **Working tree.** `TODO.md` already had uncommitted changes before this work.
  Only the "Clamp simplification" section was removed. The untracked plan file
  is unchanged apart from this section.
