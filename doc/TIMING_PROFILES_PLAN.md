# Timing Profiles Plan

## Goal

Replace individual timing parameters with a build-generated catalog of system
timing profiles. A preset selects one stable system profile ID; the profile
selects among its timing modes using runtime inputs and applicable global
options.

Keep one pixel-domain `frameh-fetch.slang` and preserve the contract's independent
getters. All timing-dependent passes must resolve the same profile from the
same original-source inputs.

## Current Status

- SFC NTSC, PAL, PAL-M and PAL-N use profile 1; PSX NTSC and PAL use profile 2.
  Generic SD systems use canonical 525/60 and 625/50 timing in profile 3,
  including PAL-M/PAL-N carrier remaps. Mega Drive uses profile 4 and Neo Geo
  uses profile 5, and PC Engine uses profile 6. Profile 0 is Arcade General: it has no
  catalog entry, and `send-arcade-timing.slang` derives its timing at run time from the source
  size, `OriginalAspectRotated` and `OriginalFPS`. See [the JAMMA plan](JAMMA_TIMING.md).
  Legacy timing controls have been removed.
- Build-time generation validates the catalog and writes focused timing modules
  under `out/shaders/include/`; generated shaders are not source files. The
  build also generates the filter tap includes in the output tree.
- Packed raster storage, physical sync, cumulative sample boundaries and
  presentation deskew account for the SFC exceptional lines and PSX line
  pattern. SD DSP uses unsnapped 32 MHz working and 16 MHz output rates;
  VGA retains its separate variable-rate path.
- Regression tests cover profile selection, exact field phase, exceptional
  lines, fractional sample boundaries, capacity and presentation geometry.
  Representative shaders have been compiled and linked, but the fixed-rate
  migration has not yet been visually validated in RetroArch on a GPU.
- Timing selection and field geometry remain runtime-dependent. Profile
  selection and raster descriptors are resolved per vertex; fragment raster
  mapping still uses double-precision arithmetic.
- Famicom waveform timing uses the contract; SFC profile 1 can provide an
  estimate until a dedicated Famicom profile is available.
  Additional system profiles remain open. Direct validation of `filter.slang` and
  `noise-svideo.slang` is also blocked by their existing missing includes.

## Profile Data

Each profile describes one system and contains:

- An explicit, stable ID and a default timing mode.
- One or more named timing modes with exact clock and carrier ratios, field
  lengths and ordering, interlace behavior, and system-specific line adjustments.
- The supported output modes for each timing mode, documented independently
  from the rules that select timing. Multiple output modes may share one timing
  mode; an output mode is not itself a timing mode.
- Ordered selection rules and any supported option-driven remapping.
- References and confidence for the timing data; preset estimates are not
  automatically verified hardware measurements.

An arcade system may have one timing mode, a console may have several, and a
computer may have many. A single SFC NTSC timing mode covers all eight documented
NTSC output modes, including progressive and interlaced output.

Each timing mode declares `line_standard`, either `525` or `625`. It is the
single source for region defaults (setup, colorimetry, PAL selection, color
lock, conversion weight and RF channel set) and for the square-pixel reference
clock; none of these are inferred from `OriginalFPS` or a line count. Mode zero
is treated as 525-line. Arcade General has no catalog raster, and its line standard and
reference clock come from the arcade send.

### Adding arcade and multiscan timings

The beam derives pixel aspect ratio as the square-pixel reference clock divided
by the effective dot clock (pixel clock over clock factor), on a 4:3 raster that
`ASPECT` then stretches. The reference belongs to the monitor's visible window,
not to the scan frequency alone.

- **Fixed-frequency monitors** (15, 24, 31 kHz): add modes to a profile and set
  `reference_clock_hz` (integer hertz or `[numerator, denominator]`) to the
  square-pixel clock of one progressive field, computed as
  `(4/3 x visible lines) / visible line time`. Without it, the clock follows
  `line_standard`, which suits 15 kHz only. `raster.horizontal_modes` must give
  the real clock divisors. `line_standard` is still required; it only selects
  region defaults, so use 525 where no broadcast standard applies.
- **Limits:** a profile holds at most eight modes, and a new profile ID also
  needs the `TIMING_PROFILE` menu range raised.
- **GTF multiscan** (modes beyond IBM VGA): these are computed at run time, not
  listed here. Supply the square-pixel GTF clock for the same active lines and
  refresh rate where `display-beam-frame.inc` reads the reference clock.
  Interlaced frames double the reference, so give the per-field value.

Each timing mode declares physical line counts and durations for even and odd
fields, for both scan types, and identifies the first field at `FrameCount = 0`.
For example, SFC NTSC interlaced fields have 263 even lines and 262 odd lines;
PAL has 313 even and 312 odd. The `field_lines` values determine the current
field's storage height, while `field_clocks` determines carrier phase. Physical durations in
`field_clocks` are positive integers or exact `[numerator, denominator]` pairs. After
reduction, numerators must be less than 2^52 and denominators at most 2^20;
these bounds keep the shader's integer intermediates exactly representable.
`field_rates_hz` separately records the nominal even/odd field rates for each
scan type, transcribed from the profile's timing reference where published. It
is the source for host-reported `OriginalFPS`; average the two field rates and
round to two decimal places. Do not derive this host input from the exact
`field_clocks`, which remains the source for shader phase calculations.
Each mode specifies either `pixel_clock_hz`, a fixed integer clock up to
500,000,000 Hz, or `pixel_clock_multiplier`, an exact positive
`[numerator, denominator]` ratio relative to the subcarrier. After reduction,
each multiplier component must be at most 2^24, and the ratio at most 500.
The float clock path uses the selected clock for frequency calculations;
carrier phase uses the exact values. Profile 0 has no system timing, and its
fallback values are not used.
Neo Geo profile 5 uses fixed clocks of 24 MHz (MVS) and 24.167829 MHz (AES).
MVS has no system subcarrier; AES uses independent NTSC and PAL subcarriers of
3.579545 MHz and 4.433618750 MHz, respectively.
At 55 Hz or below, AES PAL timing is selected; otherwise MVS is selected at or
below the midpoint of the MVS/AES field rates, approximately 59.392545 Hz, and
AES above it. A rounded 60 Hz report selects AES.
All modes have 1,536 clocks per line. PAL AES has 312 lines per field and
479,232 clocks per field, adding 48 lines to the 16-line front porch; MVS,
NTSC AES retain 264 lines per field. Their 320 by 224 active picture begins at
clock 230 and line 25, after 112 sync clocks, 118 back-porch clocks, 8 sync
lines, and 16 back-porch lines. Cropped sources are centered in the active
picture; heights over 264 trigger the standard interlace inference and are not
documented Neo Geo output modes.
The `raster` section specifies the interlace detection threshold. Storage
uses the current field's line count; `FIELD_ODD` reverses field ordering.
Neither physical line count nor a nominal width alone determines field
duration: `field_clocks` accounts for shortened and lengthened lines.

Profiles specify vertical sync and back-porch lines and horizontal sync and
either front- or back-porch pixel-clock cycles; remaining blanking follows from
the field and source dimensions. SFC has 3 vertical sync lines and 15 back-porch lines,
and 100 horizontal sync clocks and 152 back-porch clocks. The vertical pulse
is asserted across all three lines; horizontal sync is asserted at the start
of every line. Line 1 starts at vertical sync: picture begins on line 19 and
at zero-based clock 252. A 224-line picture ends on line 242; a 239-line
picture extends through line 257. In a 262-line field these leave 20 or 5
blank lines at the bottom, respectively. A 1,024-clock picture leaves 88
blank clocks at the end of a normal 1,364-clock line. PAL and interlaced
fields extend downward, adding bottom blanking rather than moving the picture.
Profile 0 has no catalog sync timing; Arcade General supplies its own, as the
arcade send describes. Future profiles may
use estimates based on NTSC, PAL or GTF. Presentation centers the active area
independently of the physical storage padding. For interlaced output, beam
scaling and centering use the combined height of both fields (equivalently,
their average field height); storage still uses the current field's actual
line count.

`line_overrides` identifies exceptional line lengths by scan type, field
parity, one-based line number from the start of vertical sync, and total clock
count. SFC NTSC/PAL-M progressive odd line 259 contains 1,360 clocks; PAL
interlaced odd line 18 contains 1,368. The timing reference uses its own line
numbering for these exceptions; PAL's shift wraps across the field boundary.
The generator checks each overridden field's line lengths against its declared
`field_clocks`. The packed field and downstream signal passes use the resulting
time-ordered stream. Pixel- and working-rate streams use nearly square,
power-of-two storage strides independent of the timing line width. The final
display resamplers map the stream back to fixed-width presentation rows and
apply deskew within the resampling filter. SD rates are fixed at 32 MHz working
and 16 MHz output and are not snapped to integer line widths. Line boundaries
and field lengths round up from their cumulative physical time to the next
stored sample; the display filter uses the unrounded physical
H-sync time to correct the resulting fractional line-start displacement.
The debug deskew bypass exposes the rounded presentation instead. The mapping
adds or removes clocks at the end of the line; the timing reference does not
specify their exact placement within the blanking interval. A mode may instead
specify repeating odd/even `line_clocks`; line parity restarts at line 1 in
every field. The declared field clocks must match the summed lines and
overrides.

PSX profile 2 uses 3,412 clocks on odd NTSC lines and 3,413 on even lines;
PAL uses 3,405 throughout. Progressive fields contain 263 NTSC or 314 PAL
lines. Interlaced even/odd fields contain 263/262 NTSC and 313/312 PAL lines;
NTSC starts even and PAL starts odd. One vertical sync line and 11 back-porch
lines put the nominal picture on line 13. Horizontal sync is 100 clocks. The
nominal front porch is 100 clocks on the first line; picture placement stays
fixed relative to H-sync as line lengths change. Thus the NTSC front porch
is 100 clocks on 3,412-clock lines and 101 clocks on 3,413-clock lines.
The nominal picture heights are 240 NTSC and 288 PAL lines.
Source dimensions are centered around that nominal picture and clipped at the
physical field boundaries. Widths 256, 320, 368, 512 and 640 use clock factors
10, 8, 7, 5 and 4 respectively. The largest supported width not exceeding the
reported width is selected (widths below 256 use 256); cropping and overscan
can therefore be misidentified as another mode. Interlace is inferred above
360 lines for NTSC or 432 for PAL; cropping or overscan across these thresholds
is ambiguous. These pulse widths, positioning rules, and thresholds are profile
assumptions, not comprehensive hardware measurements.

SFC profile 1 uses maximum source widths 256 and 512 at clock factors 4 and 2.
It selects the smallest width that fits, or 512 for larger sources. Cropped
sources that fit the smaller mode are ambiguous.

PC Engine profile 6 uses horizontal widths 282, 376 and 564 as the maximum
active widths at clock factors 4, 3 and 2. It selects the smallest width that
fits the source, or 564 for larger sources, which are clipped. Cropped sources
can be misidentified when their width also fits a lower-resolution mode.
Its 237-clock horizontal blanking gate is modeled as an estimated 119-clock
sync and 118-clock back porch; the actual transition is not measured.
`horizontal_modes_fit` enables this inference; other profiles with explicit
horizontal modes select the largest nominal width not exceeding the source
width. The canonical profile estimates the factor from 82.8% of line clocks,
limited so the active source fits after its sync and back porch when possible.

This storage mapping describes integer-clock line overrides. Fractional field
durations remain supported for phase calculations, but a general sub-clock
storage representation has not been implemented.

Build-time validation should reject duplicate IDs, invalid ratios, missing
targets, and ambiguous rules without explicit precedence. Profile IDs must not
change when profiles are reordered or added. Invalid IDs and invalid runtime
inputs must produce an explicit diagnostic rather than silently selecting a
different system.

## Selection

Rules can use frontend-reported refresh rate, original source width, height,
and area. Rules select a timing mode before any derived timing is computed.
`TIMING_MODE=0` uses these rules; values 1 through 8 select the corresponding
one-based entry in the selected profile's JSON `modes` array before region
remapping. Profile 0 accepts TIMING_MODE 0 to 3 only; other values are errors.
`OriginalSize` describes the frontend input texture, not necessarily the active
video area. The initial SFC implementation assumes the documented dimensions
and nominal 50/60 Hz rates, including rates rounded to two decimal places; the
profile supplies the actual clocks rather than deriving them from those rates.

Rate-dependent shader behavior must use contract/profile operations derived
from the selected mode and current field. Shaders must not interpret
`OriginalFPS` or `FrameTimeDelta` directly as timing values; `OriginalFPS` is
only an input to profile selection, region handling, or a profile-0 fallback.
Subframe effects use the profile's current field rate multiplied by the shader
subframe count.

Region selection is independent of the profile's timing detection. The source
refresh rate selects the 525- or 625-line family; `REGION_SELECT_525` then
chooses NTSC-J, NTSC-M or PAL-M, while `REGION_SELECT_625` chooses the PAL
regional display and RF system. `OPTION_DEFAULT_REGION_525` and
`OPTION_DEFAULT_REGION_625` provide compile-time defaults, and the runtime
selectors can override them. SFC profile timing uses the 525 selector to
distinguish PAL-M from NTSC and the 625 selector distinguishes PAL-N from PAL.
If PAL-M or PAL-N system timing is unavailable,
the system uses NTSC-M or PAL-G timing respectively. Composite and S-Video
receivers follow the source carrier only when it is within 1 kHz of the
selected region's nominal carrier; otherwise they output luma only. This is a
frequency-based approximation of burst lock. A source without a subcarrier
also produces luma only; RF I/Q remains a transport signal.

The initial SFC selector uses a 55 Hz boundary, tolerant of both nominal and
documented rates. NTSC and PAL-M have the same eight documented SFC output modes
and cannot be reliably distinguished using size and refresh alone. The
[canonical timing reference](https://www.scanlineclassic.com/theory/timings.html)
describes PAL-M timings extrapolated from the maintenance guide. Its PAL-M
pixel clock is six times the 3,575,611 Hz subcarrier, i.e. 21,453,666 Hz before
rounding; the reference's displayed rates appear to use the rounded clock and
can differ in their last digits. Field lengths and even-first ordering match NTSC.

Saturn-style width-dependent clocks and computer scan-rate selection are
future profile applications, not assumptions about what the current frontend
signals can distinguish. Add them only after establishing timing references
and reliable triggers.

## Implementation Status

1. **Done:** Define the profile schema and build-time validation, and encode
   SFC NTSC, PAL, PAL-M and PAL-N plus PSX NTSC and PAL modes. The current schema
   supports subcarrier-multiplied clocks and explicit rational field durations;
   extend it before migrating systems with other clock models.
2. **Done, with efficiency work remaining:** Generate shared shader-readable
   profile data and selection logic in the build output.
   Ensure global options are visible before profile selection is compiled.
   Keep the source shader shared rather than generating `frameh` variants.
3. **Partial:** Update the contract and timing-dependent passes to resolve the profile
   consistently. Preserve exact rational field-phase arithmetic and the
   separation between physical timing and raster storage.
   The Famicom waveform shader uses explicit profile field durations and the
   packed raster; an SFC profile may be selected as an estimate.
4. **Partial:** Migrate remaining systems to stable profile IDs. Profile 0
   is Arcade General, written only by the arcade send; the catalog send writes no timing for
   it. Shared shaders no longer expose legacy timing controls. Preserve display and
   signal-chain settings; consolidating system timing does not necessarily merge NTSC and PAL
   display presets.
5. **Partial:** Parameter documentation reflects profile-backed timing. Existing
   saved presets and overrides using removed timing controls need migration.
   Keep consumer preferences and educational controls separate from hardware
   timing data.

## Next Subplan: Profile Evaluation Efficiency

Prefer generated, precomputed profile constants; resolve runtime-dependent
invariants in the vertex stage; use fragment-stage profile calculations only
when their results genuinely depend on the sample or row. Do not rely on the
driver to hoist repeated selection, eliminate branches or reduce precision.
The profile ID, frontend size and refresh, field order and debug overrides
remain runtime inputs; do not assume one mode can be fixed at build time.
Consider recommending to remove a debug override if it has a tangible
performance benefit or can simplify structure.

1. **Establish a baseline.** Audit reachable profile calls after preprocessing
   the normal, debug and relevant option variants. Record stage, call site,
   loop nesting and generated shader size, then compile representative SFC,
   PSX, legacy and VGA paths. Treat reported shader costs as source-level
   findings until measured on a GPU.
2. **Resolve draw invariants once.** Replace repeated expansion of the
   `TIMING_PROFILE_MODE` selector with a single vertex-stage selection per
   shader. Pass the selected mode and required values as flat stage inputs.
   Resolve PAL/debug selection, sync dimensions and current-profile active
   placement there as well, including `frameh`. Check that profile 0 rejects every mode, invalid
   profile diagnostics, option remapping, field ordering and mode changes.
   Do not use general structures as vertex outputs to encapsulate timing
   parameters, be explicit so that the fragment shader's dependencies are
   obvious; but do group related values into vectors when it makes sense.
3. **Generate compact mapping parameters.** Precompute invariant constants,
   line-pattern descriptors and exceptional-line metadata from the catalog.
   Select scan- and field-dependent values in the vertex stage. Separate that
   selection from the minimal sample-dependent mapping in fragments, retaining
   a general path for variable or future profiles rather than hard-coding
   current systems into individual shaders. Keep a single `frameh` shader.
4. **Reduce fragment work.** Use the selected parameters for sample-to-line
   and line-to-sample mapping; avoid profile dispatch and repeated lookups for
   invariant values. The Tx/Rx noise path now evaluates causal differences
   directly rather than using a line-aligned pyramid. Evaluate integer or
   rational arithmetic and base-plus-fraction representations before retaining
   double operations in fragment shaders; use the precision required by the
   results, not an unverified float approximation.
5. **Replace the presentation scan.** Derive a maximum physical line length
   from the selected field's line pattern and overrides instead of iterating
   through every line in each vertex. Preserve the legacy path and reject
   undersized targets, including the SFC PAL extended-line case.
6. **Verify before and after each step.** Compare generated parameters and
   mapping against the existing exact references at every line boundary,
   including samples immediately before and after exceptions, both field
   orders, interlace, mode switches and 16/32 MHz rates. Preserve cumulative
   `ceil` boundaries, PSX's 3,412-clock first line and deskew relative to
   unrounded physical H-sync. Check profile 0 (no timing written), invalid inputs, PAL-M and debug
   overrides, and exact capacity thresholds. Compile/link normal, debug and
   relevant option variants, then measure runtime and resource use on target
   GPUs and visually validate in RetroArch.

The goal is for fragment stages to receive resolved invariants and perform
only necessary sample- or row-dependent work. Report any remaining fragment
profile calls and their justification; do not treat compiler optimization as
proof that they are free.

### Efficiency work in progress

- The Tx/Rx noise passes select the profile in the vertex stage and compute
  causal differences directly from the packed signal at each sample. They no
  longer require a delta pyramid; span interpolation resolves raster alignment
  once per fragment.
- Timing-dependent source shaders now select the profile once per vertex.
  Fragment consumers receive the selected mode as a flat input; PAL and its
  debug override are also resolved in the vertex stage. `frameh` resolves
  current-profile active placement there, with a row-dependent fallback for
  future front-porch profiles with exceptional line lengths. Sync dimensions
  are likewise resolved before the fragment stage.
- Presentation capacity uses generated full-field maximum line lengths when
  the base width is the physical clock width and cumulative clock positions
  are exactly representable. Legacy, partial-field, and other width cases
  retain the line scan.
- Framing, sync, demodulation, deskew and display-filter paths now
  receive a selected flat line-pattern descriptor and exception span. Shared
  fragment mapping handles uniform and alternating lines, a single exception,
  and a general multiple-exception fallback without profile dispatch. The
  general row-dependent `frameh` fallback still calls the active-left getter
  for future front-porch profiles with exceptional lines.
- Mapping retains the existing float clock accumulation and double boundary
  arithmetic. Tests compare all current field boundaries and adjacent samples
  with the previous mapping and independent rational references, including
  16/32 MHz widths and synthetic multiple exceptions. Precision reduction
  remains open.
- A complete preprocessed baseline, target-GPU performance and resource
  measurements, and RetroArch visual validation remain open.
- Normal, debug, non-default-region and combined variants of the affected production
  paths have been linked where existing sources allow it. Independent baseline
  compilation also fails for `composite-demod` and `digital-ycbcr-filter`
  (missing `sigma_tb`), `composite-prefilter` (missing `FrameHSize`),
  `iq-demod` and `iq-filter` (missing `sinc_lowpass_hamming`), and `filter`
  and `noise-svideo` (missing includes).

## Mode-Change Phase Policy

Each timing mode has an initial carrier phase relative to the primary mode,
defaulting to zero. At any field count, calculate phase as though the selected
mode and current interlace behavior had applied since `FrameCount = 0`.
Switching modes or interlace behavior can therefore cause a phase discontinuity;
no actual elapsed-time or oscillator continuity is implied. The global phase
offset remains additive. Test mode switches and returns at the same field count.

## Verification

- Compare SFC NTSC, PAL, and extrapolated PAL-M timings with the canonical
  reference. Exercise every documented output mode under its timing mode.
- Verify PAL-M progressive phase includes the four-clock shortened odd field.
- Test rule boundaries, precedence, default behavior, region selection, invalid
  inputs, and consistent selection across passes.
- Test progressive and interlaced field lengths, field ordering, and carrier
  phase within +/-1 degree, including long-running field counts and the chosen
  mode-transition behavior.
- Verify packed sample counts, exceptional-line boundaries, sync placement,
  and presentation row mapping for both field orders and sample rates.
- Exercise equal half-line fields, fractional-clock durations, and geometry
  independent of physical timing.
- Verify generated preset IDs and representative shader variants, then test
  actual frontend/core refresh and dimension reporting.
- Measure shader compilation size, runtime cost, sampler and push-constant
  limits, and framebuffer capacity. Build-time generation does not remove
  runtime resource limits.
