# Arcade General (JAMMA) timing plan

Status: the design is final, and implementation is done. Steps 1 to 7 are done. The D3D12
real-core vertical check is deferred for upstream investigation; see the step 7 notes. The [timing refinement](jamma/timing-refinement-plan.md) is done. It came
before the rest of step 5.
Notes and deviations are in [doc/jamma/](jamma/README.md).

## Progress

Update this table and the step's checkboxes in the commit that completes the work. A step is
`Done` only when all of its exit criteria are met. Status values: `Not started`,
`In progress`, `Blocked` (say why below the table), `Done`.

| Step | Work | Status | Commit |
| --- | --- | --- | --- |
| 1 | [Derivation model](#step-1-derivation-model) | Done | `bb7e1762` |
| 2 | [Retire old profile 0](#step-2-retire-old-profile-0) | Done | `9bc9dd62` |
| 3 | [Arcade Timing send](#step-3-arcade-timing-send) | Done | `48a11161` |
| 4 | [System pipeline and SD presets](#step-4-system-pipeline-and-sd-presets) | Done | `42735a9d` |
| R | [Timing refinement](jamma/timing-refinement-plan.md) | Done | `2b5bc649` |
| 5 | [Medium presets](#step-5-medium-presets) | Done | `87983a21` |
| 6 | [High presets](#step-6-high-presets) | Done | `11c3461f` |
| 7 | [Documentation and final validation](#step-7-documentation-and-final-validation) | Done | |

Step 4: all seven 4:3 captures are accepted. The 1024x768 capture was re-rendered after the
diagnostic fix and reviewed. See the [step notes](jamma/step-4-sd-presets.md).

## Goal

Arcade General replaces timing profile 0 and the "unprofiled" behavior that went with it,
which is obsolete. It is timing mode 0 and has no catalog entry: the
send shader derives the timing at run time from the source size, `OriginalAspectRotated` and
`OriginalFPS`. The size and aspect are accurate. `OriginalFPS` is accurate to about 2 to 4
decimal places, so the modeled field rate stays close to it without being pinned to it. The
profile does not try to reproduce a
specific board; a board that needs exact timing gets a catalog profile, as Neo Geo has.

The profile is RGB only and defines no subcarrier.

## Presets

The user picks a preset by monitor. The *monitor* is fixed by the preset, and the *class* of
the content is detected at run time. A monitor shows its own class and every lower one.

| Presets in `arcade/` | Classes shown | Display pipeline | Output rate |
| --- | --- | --- | --- |
| `jamma-sd` | Low | `disp/crt-rgb-sd` (existing) | 16 MHz |
| `jamma-med`, `jamma-med-interlace` | Low, medium | `disp/crt-rgb-med` (new) | 24 MHz |
| `jamma-hi`, `jamma-hi-interlace` | Low, medium, high | `disp/crt-rgb-hi` (new) | 32 MHz |

Every arcade preset sets all three parameters explicitly and relies on no default:

| Preset | `TIMING_PROFILE` | `ARCADE_MONITOR` | `ARCADE_INTERLACE` |
| --- | --- | --- | --- |
| `jamma-sd` | 0 | 0 | 1 |
| `jamma-med` | 0 | 1 | 0 |
| `jamma-med-interlace` | 0 | 1 | 1 |
| `jamma-hi` | 0 | 2 | 0 |
| `jamma-hi-interlace` | 0 | 2 | 1 |

- Content above the monitor's class fails the Timing verdict and shows the diagnostic color.
- `jamma-sd` also rejects field heights above 300: no SD monitor shows that many lines.
  This allows up to 300 lines progressive and 600 interlaced, which covers 288p and 576i.
- All presets share one system pipeline, `sys/rgb-jamma`. Its working rate follows the
  detected class: 32, 48 or 64 MHz.
- `jamma-sd` is always interlace capable, because an SD monitor cannot show tall progressive
  content, so the height is unambiguous. The ambiguity starts at medium res, so `jamma-med`
  and `jamma-hi` never assume interlacing and have `-interlace` variants.

## Verdict

Feasible. The passes of the SD RGB pipeline read their geometry from the `Timing` texture
rather than from a profile, so a new Timing send replaces most of the work.

- **`jamma-sd`** needs the new send and the shared system pipeline. Its display pipeline is unchanged.
- **`jamma-med`** and **`jamma-hi`** also need larger display textures and a display filter that
  accepts more working-to-output ratios.
- **High-res content** also needs a higher index limit in the bandlimit pass.

## What the RGB pipeline needs

### Already works

- **Working rate.** `sys-bandlimit`, the noise passes, the clamp and the RGB filter take
  width, length and rate from Timing records 8 and 9. 32 MHz is fixed only in the Timing send
  and in the generated sample tables behind it.
- **Output rate.** `send-display-beam-setup` passes a literal 16.0, but
  `sample_geometry_from_values()` treats that as "use the output geometry in Timing". It is
  correct at 24 and 32 MHz too, so `send/disp/rgb-sd` can serve all three monitors.
- **No subcarrier.** The Timing verdict accepts a carrier of zero, and `noise-txrx-dsp` treats
  zero as no carrier. MVS timing already does this.
- **Half lines.** The canonical profile already uses 262.5-line fields.
- **Fractional dots per line.** Passes need a whole number of clocks per line and a whole clock
  factor, not whole dots. PSX timing already has fractional dots.
- **Pixel aspect.** When the reference clock for a mode is zero, the beam send derives pixel
  aspect from `OriginalAspect`. Arcade General needs exactly that.

### Must change

| Item | Today | Needed |
| --- | --- | --- |
| Mode 0 | "Unprofiled" paths in the sync, clamp, `framev`, beam and phase code | Paths removed; mode 0 is Arcade General |
| Working texture | 1024 x 1024 (1,048,576 samples) | 2048 x 1024; high res needs 1,066,667 samples at 60 Hz |
| `sys_bandlimit_sample_position()` | Rejects output indices of 2^20 or more | 2^21, with the sampling evidence extended to match |
| `display_fixed_sample_position()` | Working/output ratio of 2, or 1 without a shift | Ratios 1, 4/3, 3/2 and 2, all with a shift |
| Display texture sizes | 2048 x 512 filter, 654-row `framev` | Per monitor, below |

**Old profile 0.** Mode 0 currently selects approximate paths. Sync and clamp ignore the
published sync widths, `framev` takes the field from `FrameCount`, and the beam uses a source
width of 1. These paths, and the generator's `unprofiled_value` cases, are removed. Arcade
General then takes mode 0 and follows the same paths as every other mode. The two tables read
with that number already return what it needs: line standard 525 (region defaults only) and
reference clock 0.

**Color passes.** `color` and `display-rgb-amp` do not read Timing. They call
`timing_profile_select()` for the line standard. It already returns 0 for profile 0, and only
needs to accept `TIMING_MODE` 1 to 3 as well.

**Working texture.** 2048 x 1024 holds 2,097,152 samples, enough for 64 MHz down to about
30.5 Hz. A 2048 x 2048 texture would double the cost of every later system pass and add only
lower refresh rates. The packed layout stays 1024 wide for shorter fields.

### Working-to-output ratios

A fixed output rate per monitor and a detected working rate give six combinations:

| Monitor | Low, 32 MHz | Medium, 48 MHz | High, 64 MHz |
| --- | --- | --- | --- |
| SD, 16 MHz | 2 | - | - |
| Medium, 24 MHz | 4/3 | 2 | - |
| High, 32 MHz | 1 | 3/2 | 2 |

The display filter must map output index `i` to input position `i * p / q` for a small whole
`p` and `q`. This stays exact in integer arithmetic. `p / q` must come from the nominal rates,
not from the two line widths, because 4/3 of a width is not exact in binary32. The filter setup
also writes a constant ratio of 0.5, which must follow the rates.

The VGA filter path does not solve this. It accepts arbitrary ratios, but only with a whole
input width, and the working line width is fractional.

### Display texture sizes

| Pipeline | Filter output | `framev` rows | Line scale in `framev` |
| --- | --- | --- | --- |
| `crt-rgb-sd` | 2048 x 512 | 654 | 262 lines x2 |
| `crt-rgb-med` | 2048 x 512 | 940 | 262 x3, 393 x2 |
| `crt-rgb-hi` | 2112 x 1125 | 1260 | 262 x4, 393 x3, 524 x2 |

- `framev` scales by `floor(rows / full lines)`. A progressive scale of 1 has no scanline
  gaps, so progressive content needs at least 2. Interlaced content needs only the full frame
  to fit. The medium and high sizes meet both down to 50 Hz.
- The high filter is wider than 2048 because low-res content at 32 MHz has about 2048 samples
  per line, and up to 2052 after the line count is rounded.
- The 1125 filter rows hold the largest accepted source, 1056 lines plus blanking.

### Display filter cutoffs

The cutoffs belong to the monitor, so they are preset parameters, as `disp/vga.json` already
does. Starting values scale the SD defaults with the output rate:

| Monitor | Cutoff / stopband |
| --- | --- |
| SD | 6.5 / 8 MHz |
| Medium | 9.75 / 12 MHz |
| High | 13 / 16 MHz |

These need at most 49 taps, well inside the 143-tap cap. Only a very narrow transition set in
the menu would reach the cap at 48 or 64 MHz.

## Constants

These go in `shaders/include/arcade-timing.inc`.

| Constant | Value |
| --- | --- |
| Nominal lines, low / medium / high | 262 / 393 / 524 |
| Line rate (Hz) | 15625 / 23437.5 / 31250 |
| `ref_hz` (Hz) | 135000000 / 22, then x 2.25 and x 4 |
| Working rate (MHz) | 32 / 48 / 64 |
| Output rate (MHz), by monitor | 16 / 24 / 32 |
| Class boundaries (`h`) | 328, 432 |
| Maximum source height (`H`) | 1056 |
| SD monitor maximum `h` | 300 |
| Minimum lines per active line | 1.04 |
| Maximum active fraction of a line | 0.84 |
| Clock factor bounds | `factor * dot` from 1 to 2 times the working rate, inclusive |
| Horizontal sync | `min(0.45 * blanking, 0.0735 * clocks_per_line)` |
| Horizontal back porch | `0.40 * blanking` |
| Vertical sync / back porch (lines) | 3 / `min(15, 0.6 * (lines - h - 3))` |
| Clamp porch end | `clocks_per_line` |
| Initial phase, subcarrier rate | 0, 0 |
| Working texture | 2048 x 1024 |

- `blanking` is `clocks_per_line - w * factor`. Sync, porch and `lines - h` values are rounded
  down.
- Other rounding is to nearest, with halves up: `floor(x + 0.5)`.
- The math runs in binary32. The Python reference must do the same, so that factor choices
  match.
- The line rates are the nominal lines at about 59.637 Hz.

## Timing derivation

### Inputs and heights

The only inputs from the frontend are `OriginalSize`, `OriginalAspectRotated`, `OriginalFPS`,
`FrameCount` and `TotalSubFrames`. RetroArch gives no other sign of interlacing: there is no
field flag, so the preset and the source height decide.

This document uses two heights and never mixes them:

- `w`, `H`: **source** width and height, `OriginalSize.xy`.
- `h`: **field** height, the lines of `H` in one field.

The send resolves them in this order:

1. `interlaced` is true only when the preset allows interlacing and `H` is at or above the
   monitor's [switch point](#progressive-or-interlaced).
2. `h = ceil(H / 2)` when interlaced, otherwise `h = H`.
3. The class, the line count, `PAR`, vertical blanking and the SD limit use `h`.
4. The scan switch points and the 1056 maximum use `H`.
5. The field parity is `(FrameCount + FIELD_ODD) mod 2`, with the first field even. The active
   lines of that field are `floor((H - parity + 1) / 2)`, and source line
   `2 * field_line + parity` is shown. A progressive field shows all `H` lines.

The active line count in step 5 and the placement in record 3 follow `get_frameh_state()`. The
beam's fallback pixel aspect uses the full frame height, `OriginalAspectRotated * H / w`, which
matches `PAR` for an interlaced field doubled.

### 1. Content class

| Class | Field height `h` | Nominal lines | Line rate | `ref_hz` | Working rate |
| --- | --- | --- | --- | --- | --- |
| Low | below 328 | 262 | 15.625 kHz | 135/22 MHz (6.136) | 32 MHz |
| Medium | 328 to 431 | 393 | 23.4375 kHz | 2.25 x low (13.807) | 48 MHz |
| High | 432 to 1056 | 524 | 31.25 kHz | 4 x low (24.545) | 64 MHz |

- Source heights `H` above 1056 are undefined and must fail the Timing verdict.
- `TIMING_MODE` 1, 2 and 3 force low, medium and high. Zero detects the class.
- The low line rate is 262 lines at 59.637 Hz. The others scale with the nominal line count.
- `ref_hz` is the square-pixel clock of one progressive field. It scales with line rate times
  visible lines, hence the squares of 1.5 and 2.

### 2. Lines per field

`fps` and the dot clock fix only the product of dots per line and lines. The line rate is the
extra assumption that separates them:

```text
n = line_rate / fps
progressive: lines = max(floor(2 * n + 0.5) / 2, ceil(1.04 * h))
interlaced:  lines = max(floor(n) + 0.5,         ceil(1.04 * h - 0.5) + 0.5)
h_frequency = lines * fps
```

Both interlaced terms give a whole number plus a half, so the minimum cannot turn an
interlaced field into a whole one. The nominal count is the starting
estimate, and `fps` then corrects it. Keeping 262 for every source would put 54.7 to 55.2 Hz
boards near 14.4 kHz, although their real line rates are 15.6 to 15.8 kHz.

### 3. Dots per line

```text
PAR  = OriginalAspectRotated * h / w (h is the field height)
dot  = ref_hz / PAR
dot  = max(dot, w * h_frequency / 0.84)
dots = dot / h_frequency            (not rounded)
```

The 0.84 limit guarantees a minimum of horizontal blanking. At 4:3 the visible time is
`(4/3) * h / ref_hz`, which grows with height: at 15.6 kHz, 256 lines leave about 8 us of
blanking, and about 294 lines leave none. The limit affects only blanking and horizontal
sharpness, because picture shape comes from `OriginalAspectRotated`. Both limits, 1.04 and 0.84, are
initial values to tune.

### 4. Clock factor

`dots` stays fractional. The factor is the whole number that brings the master clocks per line
closest to a whole number:

```text
half_lines = (2 * lines) is odd
for each factor with working_rate <= factor * dot <= 2 * working_rate:
    exact  = factor * dots
    clocks = 2 * floor(exact / 2 + 0.5)   when half_lines   (forced even)
             floor(exact + 0.5)           otherwise
    error  = |clocks / exact - 1|
choose the smallest error, then the smallest factor
```

The error is measured after the parity constraint, so a factor whose nearest whole count is
odd competes with its nearest even count.

The pixel clock is then `factor * dot`, exactly, and is refined into the rest of the timing in
[the next section](#5-refinement). The effective dots per line are `clocks / factor`. The aspect
is kept to within 125 ppm for the 12 sources below. Rounding dots to an even integer could be off
by about 2,500 ppm.

- **The lower bound** keeps sharpness stable. The bandlimit cutoff is half the lower of the
  pixel clock and the working rate, so above this bound it no longer depends on the factor.
- **The upper bound** keeps the ratio within the reference design of the bandlimit tap cap,
  64 MHz into 32 MHz.
- **An even clock count** on half-line fields keeps clocks per field whole.

**The result is a self-consistent clock, not the board's divider.** In a simulation with four
possible factors, the search found the true one every time when the dot estimate was within
10 ppm. It found 39% at 100 ppm and did no better than chance at 0.1%. The estimate here is
off by 2 to 13%. A 0.1% change in the reported aspect can select another factor, which is
harmless because of the lower bound.

### 5. Refinement

The clock count was rounded, so the line rate is derived again from the exact pixel clock, and
the line count and field rate from it. This runs once:

```text
pixel_clock = factor * dot
h_frequency = pixel_clock / clocks
lines       = snap(h_frequency / fps)      (the rounding and minimum of step 2)
field_rate  = h_frequency / lines
```

A progressive field with an odd `clocks` snaps to a whole line count, which keeps whole clocks
per field. Everything below uses these final values. The field rate differs from `OriginalFPS` by the
rounding, up to about 125 ppm for the board sources below and more for tall rasters with few
clocks per line. The exact rules and test cases are in the
[refinement plan](jamma/timing-refinement-plan.md).

### 6. Sample geometry

```text
working_width = working_rate / h_frequency
output_width  = output_rate / h_frequency
```

Records 8 and 9 publish the nominal rates exactly, because the display filter derives its
ratio from them.

### 7. Sync and blanking

These are estimates with no hardware source:

- Horizontal sync: 45% of horizontal blanking, at most 7.35% of the line. Back porch: 40% of
  blanking.
- Vertical sync: 3 lines. Back porch: 15 lines, or 60% of the remaining blanking if less.
- No line exceptions. The odd, even and nominal line lengths are equal.

## Check against known boards

The method was run on 12 sources at 4:3. **The hardware figures were recalled from MAME driver
parameters and have not been checked against a source.** They show that the result is
plausible; they are not targets.

| Source | fps | Lines, derived / board | Dots, derived / board | Factor | Clocks per line |
| --- | --- | --- | --- | --- | --- |
| CPS1 384x224 | 59.637 | 262 / 262 | 504.875 / 512 | 8 | 4039 |
| Neo Geo MVS 320x224 | 59.186 | 264 / 264 | 420.778 / 384 | 9 | 3787 |
| TMNT 320x224 | 59.186 | 264 / 264 | 420.778 / 384 | 9 | 3787 |
| Cave 68000 320x240 | 57.551 | 271.5 / 271.5 | 392.750 / unknown | 8 | 3142 |
| Irem M72 384x256 | 55.018 | 284 / 284 | 457.143 / 512 | 7 | 3200 |
| Toaplan 1 320x240 | 55.162 | 283.5 / 282 | 392.400 / 450 | 10 | 3924 |
| Midway T-unit 400x254 | 54.707 | 285.5 / 289 | 476.250 / 506 | 8 | 3810 |
| Pac-Man 288x224 | 60.606 | 258 / 264 | 378.429 / 384 | 7 | 2649 |
| Sega System 24 496x384 | 57.524 | 407.5 / 424 | 590.500 / 656 | 4 | 2362 |
| Atari System 2 512x384 | 60.096 | 400 / 416 | 609.500 / 640 | 4 | 2438 |
| VGA 640x480 | 59.940 | 521.5 / 525 | 785.200 / 800 | 5 | 3926 |
| SVGA 800x600 | 60.317 | 624 / 628 | 952.333 / 1056 | 3 | 2857 |

## Progressive or interlaced

Size and frame rate cannot separate 480i at 15 kHz from 480p at 31 kHz, but the monitor
usually can. In the interlace capable presets, the source height selects the scan:

| Preset | Progressive `H` | Interlaced `H` | Diagnostic |
| --- | --- | --- | --- |
| `jamma-sd` | 300 and below | 328 to 600 | 301 to 327, above 600 |
| `jamma-med-interlace` | below 432 | 432 to 863 | 864 and above |
| `jamma-hi-interlace` | below 656 | 656 to 1056 | above 1056 |

Expected results at the boundaries, with `TIMING_MODE` 0 (`p` progressive, `i` interlaced):

| `H` | `jamma-sd` | `jamma-med` | `jamma-med-interlace` | `jamma-hi` | `jamma-hi-interlace` |
| --- | --- | --- | --- | --- | --- |
| 300 | low p | low p | low p | low p | low p |
| 301 | diagnostic | low p | low p | low p | low p |
| 327 | diagnostic | low p | low p | low p | low p |
| 328 | low i | medium p | medium p | medium p | medium p |
| 600 | low i | diagnostic | low i | high p | high p |
| 601 | diagnostic | diagnostic | low i | high p | high p |

The class of interlaced content comes from its field height. The high preset therefore treats
480 and 600 lines as progressive, and 768 and 1024 lines as interlaced. A 480i game belongs on
the SD or medium preset.

## Send contract

The arcade send writes the same 1016 `Timing` layout as the catalog send, so consumers do not
change. It cannot use the helpers that look values up by mode: `get_frameh_state()`,
`sys_yc_frame()`, the storage length, sample geometry, line rate, sync, porch and field rate
functions all read generated tables. The send computes records 0 to 10 from the derived values
instead:

- No subcarrier: phase 0, subcarrier rate 0, PAL off.
- No line exceptions: a uniform raster pattern.
- Field rate `field_rate` from the refinement, subframe rate `field_rate * TotalSubFrames`.
- The first field is even, reversed by `FIELD_ODD`.

Two preset parameters configure it: `ARCADE_MONITOR` (0 SD, 1 medium, 2 high) and
`ARCADE_INTERLACE` (0 never, 1 by source height). One rule decides the scan:

```text
switch     = 328, 432 or 656 for ARCADE_MONITOR 0, 1 or 2
interlaced = ARCADE_INTERLACE == 1 and H >= switch
h          = interlaced ? ceil(H / 2) : H
```

With `ARCADE_INTERLACE` 0, every `H` is progressive.

The send writes zero to every texel, which fails the version check, when any of these holds:

- `w`, `H`, `fps` or `OriginalAspectRotated` is not finite and positive.
- `TIMING_PROFILE` is not 0.
- `H` is above 1056.
- The detected or forced class is above the monitor's class.
- The monitor is SD and `h` is above 300.
- `TIMING_MODE` is above 3.
- No clock factor satisfies the bounds.
- The working or native field does not fit its texture, as below.

### Field fit

Widths are not rounded to whole samples, as in the SD path today:
`working_width = working_rate / h_frequency`. A field includes its blanking lines, so `lines`,
not `h`, sets its size.

| Stream | Sample count | Packed texture | Largest count |
| --- | --- | --- | --- |
| Working | `L = ceil(working_width * lines)` | 2048 x 1024 | 2,097,152 |
| Native | `L = ceil(clocks_per_line * lines)` | 2048 x 2048 | 4,194,304 |

The packed width is the smallest power of two whose square is at least `L`, and the rows used
are `ceil(L / packed_width)`. A field fits when both are within the texture. The send computes
the packed width with integer operations. The existing float `log2` form is not reliable just
above 2^20 samples, which high res reaches near 61 Hz.

Because `h_frequency = lines * field_rate`, the working count is `working_rate / field_rate` to
within rounding, and `field_rate` is close to `fps`, so high res needs about 30.5 Hz or more.

The display textures are sized per pipeline and checked by the passes, not by the send: the
filter needs `ceil(output_width)` columns and `ceil(lines)` rows, and `framev` needs
`ceil(lines)` rows progressive or `2 * lines` interlaced.

## Compatibility

- **Shipped presets.** Each catalog preset sets `TIMING_PROFILE` 1 to 6 and is unaffected.
- **Custom and third-party presets.** A preset that uses the catalog send with
  `TIMING_PROFILE` 0, or without setting it, is no longer supported. It shows the diagnostic
  color instead of the old approximate picture. The fix is to set a profile from 1 to 6, or to
  use the arcade send. `NEWS` must say so.
- **Mismatched arcade presets.** The arcade send rejects any `TIMING_PROFILE` other than 0,
  because the color passes read that parameter. A custom preset that overrides it fails
  visibly instead of mixing two timings.

## Known limits

- **Scanline gaps on tall progressive content.** On the high preset, progressive sources above
  about 600 lines draw at a `framev` scale of 1, without gaps.
- **Tall progressive sources.** 1280x1024 at 60 Hz has only about 1,000 working samples per
  line at 64 MHz, fewer than its pixels. It is accepted but blurred.
- **Progressive sources above 40 kHz line rate.** The clamp needs a clock window between the
  end of sync and the active start. At the 16% blanking minimum that window closes above about
  40 kHz, because `1 - a` must be at least 4e-6 times the line rate. `jamma-hi` 1024x768 at 60 Hz
  (47.9 kHz) shows the diagnostic over the whole frame. 800x600 at 60 Hz (37.6 kHz) passes.
  Interlaced sources run at half the line rate. The 0.84 limit stays, because lowering it changes
  the dot clock of other sources.
- **Rotated games.** The source arrives unrotated, as the monitor scans it, and the frontend
  turns the final pass. No pass rotates the image. The send reads `OriginalAspectRotated`,
  which for 90 and 270 degrees undoes the inversion RetroArch applies to `OriginalAspect`, so
  it is the raster's own aspect: 4:3 where `OriginalAspect` is 3:4. The monitor, its controls
  and the bezel are laid out in raster orientation and turn together. Vulkan sizes
  viewport-scaled passes for this; D3D12 sizes them differently and needs a real-core test.
- **Core settings.** Square-pixel aspect options and cropping change the derived timing. A
  core that reports a rounded rate, such as 60 Hz, moves the line count.

## Requirements for every step

These apply to every file a step touches, not only to new code.

**Doc comments.** Each global has one: functions, constants, structs, uniform and push blocks,
samplers and stage variables. Missing or incomplete comments already in a touched file are
filled in. Shaders use the form in `shaders/include/timing-send.inc`:

```glsl
// One-line summary of what it does.
//
// Parameters:
//   - `name`: meaning, units and valid range
//
// Returns: meaning, units and the value on invalid input
```

A function describes every parameter, including `out` parameters. Omit `Parameters` when there
are none and `Returns` for `void`. Non-function globals need the summary only. Python uses
docstrings with the matching `Args` and `Returns` sections. Comments for a generated include
are written by its generator and in its IDE prototype.

**Unit tests.** Every pure function in a touched file has a direct unit test: GLSL through the
Vulkan harness with `SCANLINE_VULKAN_TESTS=1`, Python through `unittest`. An existing direct
test counts. Expected values are computed independently of the code under test.

**Every step** also ends with these:

- [ ] `python scripts/lint_shaders.py --strict-structure` and `python scripts/lint_py.py` pass.
- [ ] `python build.py` succeeds.
- [ ] The doc comment and unit test requirements are met for the files touched.
- [ ] The step's focused tests pass. Checks that were not run are reported.

Rendered output of existing presets must not change, and no existing tolerance or expected
value is loosened.

## Visual baselines

Visual checks use static images rendered by the librashader CLI, so no emulator core is
needed. Each capture sets the source image, `--aspect-ratio`, `--frames-per-second`, `--frame 1`,
`--dimensions 1920x1080` and the Vulkan runtime. The CLI version is recorded with the captures.

Fixtures are PNG test patterns added under `tests/share/pixmaps/arcade/`. Each has a one-pixel
border around the whole source, a grid, a centered circle, single-pixel line groups and a flat
mid-gray patch. They are captured at 4:3, and the 320x224 fixture also as a rotated vertical game at 3:4 and unrotated at 3:2, because
not every system is 4:3.

| Fixture (`w`x`H`), fps | `jamma-sd` | `jamma-med` | `jamma-med-interlace` | `jamma-hi` | `jamma-hi-interlace` |
| --- | --- | --- | --- | --- | --- |
| 320x224, 59.185606 | low p | low p | low p | low p | low p |
| 320x240, 59.94 | low p | low p | low p | low p | low p |
| 384x224, 59.637405 | low p | low p | low p | low p | low p |
| 512x384, 60.096154 | low i | medium p | medium p | medium p | medium p |
| 640x480, 59.940476 | low i | diagnostic | low i | high p | high p |
| 800x600, 60.316541 | low i | diagnostic | low i | high p | high p |
| 1024x768, 60 | diagnostic | diagnostic | medium i | diagnostic | medium i |

Each preset step captures its own columns, including the diagnostics. The 320x224 fixture is
also captured with `arcade/neogeo` for comparison.

A capture is accepted when:

- No pixel has the diagnostic color, or the whole picture does where the table says so.
- The drawn aspect ratio is within 1% of `OriginalAspectRotated`: the `--aspect-ratio` value,
  inverted for the rotated capture. It is measured with `tools/measure_capture_aspect.py` on a
  second render that differs only in having deflection, screen angles and magnetic correction at
  zero. The sizes stay at the preset's values, so the border may be off screen: the tool takes the
  ratio from the grid pitch in the middle of the picture. The design makes the ratio exact: dot
  clock, rounding and blanking do not change it, so a larger error is a bug.
- A progressive capture with `H` up to 384 has one scanline per source line. Taller rasters
  cannot be resolved reliably in 1080 rows.
- A reviewer has looked at the capture rendered with the preset's parameters unchanged, and
  recorded any tuned parameter values.

Accepted captures are kept as the baseline for later steps and archived as described in
`evidence/README.md`. A later step must reproduce them or explain the difference.

`arcade/neogeo` is a side-by-side reference, not an expected image. It uses a catalog dot
clock and a reference clock, so its picture is expected to be about 10% wider than
`jamma-sd` and to differ slightly in sharpness. Those two differences are explained; any other
must be.

## Implementation steps

### Step 1: Derivation model

Work: add the pure math as `shaders/include/arcade-timing.inc`: class and scan selection,
lines, dots, clock factor, sample geometry, sync and blanking. It takes explicit arguments and
reads no texture or push constant.

Exit criteria:

- [x] `tests/shader_tests/test_arcade_timing_pure_functions.py` covers every function.
- [x] All 12 sources in the board table give the listed lines, factor and clocks per line.
- [x] A half-line case where a factor's nearest whole clock count is odd gives an even count.
- [x] Odd interlaced source heights give the field heights and active lines of both parities.
- [x] The field fit function is tested directly, asserting packed width, rows and result:
      working counts 2^20 (1024 x 1024), 2^20 + 1 (2048 x 513), 2^21 (2048 x 1024) and
      2^21 + 1 (rejected); native counts 2^22 (2048 x 2048) and 2^22 + 1 (rejected).
- [x] A row boundary is tested: `packed_width * k` gives `k` rows and one more sample gives
      `k + 1`.
- [x] Every cell of the [boundary table](#progressive-or-interlaced) is a test case.
- [x] Both sides of 300, 328, 432, 600, 656, 864 and 1056 lines give the listed class, scan or
      rejection.
- [x] Half-line fields give a whole number of clocks per field.
- [x] Each rejection in [Send contract](#send-contract) that the math can detect has a test.

### Step 2: Retire old profile 0

Work: remove the mode 0 "unprofiled" paths from the shared shaders (sync, clamp, `frameh`,
`framev`, beam, phase and Famicom includes) and the `unprofiled_value` cases from
`scripts/generate_timing_profiles.py` and its IDE prototypes. Make the selector accept
`TIMING_MODE` 0 to 3 for profile 0, and make `send-timing.slang` reject mode 0. Remove or
rewrite the tests of the old behavior, and replace the old profile 0 text in
`TIMING_PROFILES_PLAN.md`, `PARAMETERS.md`, `cfetch/CONTRACT_FETCH_API.md` and the
`TIMING_PROFILE` menu label. The Pseudo64 experiment includes are changed only as far as needed
to compile.

Exit criteria:

- [x] A search finds no remaining mode 0 special case in production shaders or the generator.
- [x] A timing texture test shows that the catalog send writes zero for profile 0.
- [x] `tests/test_generators.py` checks the selection and the rejected `TIMING_MODE` values.
- [x] Values and rendered output for profiles 1 to 6 are unchanged.
- [x] Every shipped catalog preset sets `TIMING_PROFILE`, checked by a test, because the menu
      default of 0 now means Arcade General.

### Step 3: Arcade Timing send

Work: add `shaders/send-arcade-timing.slang` under the `Timing` name, following
[Send contract](#send-contract). Preset parameters set the monitor class and whether
interlacing is allowed. Reuse `timing_send_frameh_record()` and `timing_send_valid()`. Add the
exception for `OriginalFPS` to `shaders/AGENTS.md`.

Exit criteria:

- [x] `tests/shader_tests/test_arcade_timing_send.py` checks records 0 to 10 for each monitor
      and class, both scan types and both field parities.
- [x] Every rejection in [Send contract](#send-contract) writes an all-zero texture.
- [x] `cfetch_timing_valid()` accepts every accepted payload.
- [x] The single-shader harness compiles the send.

### Step 4: System pipeline and SD presets

Work: add the `send/sys/timing-arcade` and `sys/rgb-jamma` pipelines, the `sys/arcade`
parameters and `arcade/jamma-sd`. The system parameters set only
`TIMING_PROFILE` 0; composite sync and unity gain are already the defaults. The display
parameters are those of `arcade/neogeo`. Add the test pattern fixtures, and extend the
compilation harness: it builds its cases from the timing catalog, which has none for profile 0,
and does not pass an aspect ratio to librashader.

Exit criteria:

- [x] The preset builds and compiles on RetroArch with Vulkan and D3D12.
- [x] A 320x224 source renders with no diagnostic color.
- [x] The harness runs arcade cases with the fixture's size, rate and aspect ratio.
- [x] The SD captures meet the [visual baselines](#visual-baselines).
- [x] A test reads the built preset and finds the parameters in the preset table.
- [x] `H` = 240 renders progressive, `H` = 480 renders interlaced (`h` = 240), and `H` = 320
      shows the diagnostic.

### Step 5: Medium presets

Work: extend `display_fixed_sample_position()` to the ratios 4/3 and 3/2 and to a shifted
ratio of 1, derive the ratio from the nominal rates in the filter setup and filter, add
`disp/crt-rgb-med` and its parameters, and add `arcade/jamma-med` and
`arcade/jamma-med-interlace`. Start from `disp/arcade-flat` and `disp/tvl-a-600`, and tune by
eye. The high presets start from the same.

Exit criteria:

- [x] Sampling tests cover all six ratios, including shifts and the field boundaries.
- [x] Results at a ratio of 2 are unchanged.
- [x] Low and medium content fits the textures from 50 to 62 Hz, with a progressive line
      scale of at least 2.
- [x] Both presets compile on RetroArch with Vulkan and D3D12.
- [x] The preset parameter test covers both presets.
- [x] The medium captures meet the [visual baselines](#visual-baselines).

### Step 6: High presets

Work: raise the index limit in `sys_bandlimit_sample_position()` to 2^21, add
`disp/crt-rgb-hi` and its parameters, and add `arcade/jamma-hi` and
`arcade/jamma-hi-interlace`.

Exit criteria:

- [x] Sampling tests pass for output indices from 2^20 to 2^21, written before the limit is
      raised.
- [x] Low, medium and high content fits the textures from 50 to 62 Hz, with a progressive line
      scale of at least 2 up to 600 lines. Above 600 lines the scale is 1, the known limit.
- [x] Both presets compile on RetroArch with Vulkan and D3D12.
- [x] The preset parameter test covers both presets.
- [x] The high captures meet the [visual baselines](#visual-baselines).
- [x] One vertical game is tried on a real core.

### Step 7: Documentation and final validation

Work: update `TIMING_PROFILES_PLAN.md`, `PARAMETERS.md`, `filter_taps.md`,
`cfetch/CONTRACT_FETCH_API.md`, `README.md` and `NEWS`. Remove the Arcade General entry from
`TODO.md`.

Exit criteria:

- [x] The full test suite passes with `SCANLINE_VULKAN_TESTS=1`. 524 run, 0 failed, 1 skipped
      (MSYS platform check).
- [x] `python build.py` and `python build-trim.py` succeed.
- [x] Preset compilation passes on RetroArch stable and nightly with Vulkan, on D3D12, and
      with librashader. RetroArch 276 of 276 and librashader 2700 of 2700, every configured case.
- [x] Vertical games were tried on the target cores and the `OriginalAspect` result recorded.
      Vulkan: 1942 on FB Neo, aspect 3:4. D3D12 on a real core is deferred, see below.
- [x] `NEWS` states the profile 0 compatibility break.
- [x] Any check not run is listed here with the reason. Deferred: the D3D12 real-core vertical
      check. It is not run and is suspected to be an upstream RetroArch D3D12 bug, so it needs its
      own investigation. Details are in the [step 7 notes](jamma/step-7-documentation-and-validation.md).

## Done when

- All seven steps are `Done`.
- The five `jamma` presets ship and existing presets render as before.
- The known limits above are documented for users.

## Decisions

- The medium/high boundary is 432 lines.
- Progressive sources are accepted up to 1056 lines.
- `TIMING_MODE` 1 to 3 force the content class.
- Presets are split by monitor, with one shared system pipeline.
- The horizontal blanking limit and the corrected line estimate are accepted.
- The old profile 0 is removed, and Arcade General takes mode 0.
- `jamma-sd` rejects field heights above 300. `disp/crt-rgb-sd` stays unchanged.
  A 15.625 kHz monitor at 50 Hz has 312.5 lines per field, about 300 of them visible. Revisit
  the limit only if there is direct evidence of content that needs more.
- The working texture is 2048 x 1024.
- The presets are `jamma-sd`, `jamma-med` and `jamma-hi`. Only medium and high have
  `-interlace` variants; `jamma-sd` is always interlace capable.
- The interlace capable presets switch to interlaced at 328 lines (SD), 432 (medium) and 656 (high).
  A 480i source on the high preset is therefore treated as 480p.
- `jamma-sd` keeps interlacing for tall sources. At 15.6 kHz, 384 lines show as 384i, so an SD
  monitor never shows the diagnostic for them. This simulates the board modifications and DIP
  switches that let 24 kHz games run at 384i.
- The bandlimit texture is 2048 x 1024, which step 4 had left at 1024 x 1024.
- The make-up gain for scanlines is limited by `BEAM_LIMIT_PERCENT`. Gains up to 2 are always
  applied. The default is 38%, tuned by eye against flesh tones on an HDR display, then checked on
  SDR. It was not measured against a real monitor. See the step 6 notes.
- Progressive sources above 40 kHz line rate show the diagnostic, as the known limits say. The
  `jamma-hi` 1024x768 case is one of them. See the step 6 notes.
