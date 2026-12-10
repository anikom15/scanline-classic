# PC Engine Timing Send Prototype

## Goal and scope

Prototype a feedback-backed timing texture for the PC Engine composite
(`pceav`) pipeline. One timing pass selects the mode and publishes a
field-specific contract; consumers use that contract, not frontend timing
uniforms or generated timing profiles, for timing calculations. Expensive
field-invariant calculations formerly done in consumer vertex shaders can be
prepared in small texture sends.

This is a prototype, not a change to all presets. The consumer and professional
[`pce-cv.json`](../presetdata/input/consumer/pce-cv.json) presets have the same
pass graph but different display parameter sets; validate both. Keep the
existing presets available until the prototype is proven.

## Initial prototype

The `pceav-send` consumer and professional presets insert `send-timing`
immediately before the existing `frameh` shader. `Timing` publishes an
eleven-texel RGBA32F snapshot using the existing profile selection and
calculations. FrameH reads it from `Source` and samples image content from
`Original`. A three-texel `SystemSetup` send immediately before bandlimit
reads the `Timing` alias and publishes a validity header and bandlimit filter
design plus the DSP noise LOD limit without copying timing records. Bandlimit reads the `Timing`,
`SystemSetup` and `Sum` aliases, including the actual `SumSize` for its image
capacity check. Invalid send
dimensions or version produce the existing magenta error output. Other
presets use the clearly separated `frameh_legacy_state` path, which also
supplies the timing send. The prototype `sys-sync`, `noise-dac`, and
`sys-ybr-yc3-pixel`, and working-domain `noise-txrx-dsp` read `Timing`;
`sys-bandlimit-cv` reads both sends.
Existing presets use the corresponding `legacy-*` shaders.
The send selects its output record from interpolated `TexCoord` and
`OutputSize`, keeping both required Slang vertex inputs active without
using `gl_FragCoord`. Version 1009 carries the current field rate and its
subframe rate (computed independently using the contract), sync dimensions,
the horizontal clamp porch end, one raster exception, pixel-domain YC phase
and rates, PAL selection, working-domain geometry, profile horizontal
frequency, beam active-top placement, and FrameH state. The working frame width is encoded as four numeric
16-bit chunks in RGBA32F, preserving binary64 exactly; this is not half-float
encoding. Its shared accessors live in
[`timing-send.inc`](../shaders/include/timing-send.inc); they reject older
payload versions. The current catalog needs at most one exception per field;
the new sync shader reports unsupported larger spans in magenta rather than
misreading them. Regenerate the prototype preset and shaders together.

YC modulation and noise rendering are separated from profile-based frame
setup. The prototype YC3 and DSP noise shaders reuse their signal math without
importing the generated catalog; regional encoder setup remains based on
`OriginalFPS`. DSP noise derives its working frame, carrier status and raster
descriptor from `Timing`, reads its LOD limit from `SystemSetup`, and checks
the actual input and output allocations.

This is scaffolding, not the finished timing system: the single FrameH shader
still compiles its legacy profile path and raster helpers, and no estimator or
feedback is implemented yet. In particular, `FrameTimeDelta` does not affect
mode selection. Other prototype image passes no longer include the generated
profile catalog. The target below describes later work, not functionality
already delivered.

## Baseline and feasibility gate

The current generated preset has 27 passes: the generated menu and 26 image
passes. The relevant graph is defined by
[`sys/pce-cv.json`](../presetdata/pipelines/sys/pce-cv.json),
[`disp/crt-cv-sd.json`](../presetdata/pipelines/disp/crt-cv-sd.json), and
[`misc/post.json`](../presetdata/pipelines/misc/post.json). The system parameter
set selects timing profile 6.

The experimental timing-send variants use
[`sys/pce-cv-send.json`](../presetdata/pipelines/sys/pce-cv-send.json) and
[`disp/crt-cv-sd-send.json`](../presetdata/pipelines/disp/crt-cv-sd-send.json)
so the existing presets retain their original pass graphs.

In the current [profile data](../presetdata/timing-profiles.json), both PC
Engine modes have the same clock, 1,365 clocks per line and no line overrides:

| Mode | Field clocks | Profile field rate | Profile period |
| --- | ---: | ---: | ---: |
| `line262` | 357,630 | 60.054442 Hz | 16,651.558 us |
| `line263` | 358,995 | 59.826098 Hz | 16,715.113 us |

The periods differ by only **63.555 us**. `OriginalFPS` may stay fixed when the
core changes modes. `FrameTimeDelta` measures frontend delivery, not the
profile's physical field time, and can instead reflect presentation pacing,
skips, duplication, stalls, speed changes or subframe behavior. A stable
display-paced delta might make the two modes indistinguishable regardless of
filtering.

Before relying on delta detection, capture representative `FrameTimeDelta`,
`FrameCount`, subframe values, source sizes and independently known game/core
mode transitions in RetroArch, with vsync, frame delay, fast-forward and
subframes varied. Record distributions, missed frames and transition latency.
If the modes cannot be separated reliably, keep explicit `TIMING_MODE` and
profile selection usable; do not claim automatic switching works. A
core-specific preset can be a last resort, but cannot distinguish modes that
the frontend never exposes.

## Pipeline and texture semantics

Current prototype topology:

```text
Original -> Menu -> Timing -> FrameH -> ... -> Sum -> SystemSetup -> Bandlimit
    \                          ^                  \                     ^
     --------------------------                      ---- Sum alias ----
                    Timing alias -> SystemSetup and other consumers
```

`SystemSetup` follows `Sum` so that FrameH can keep its existing `Source`
fallback for presets without a timing alias. Bandlimit uses the `Sum` alias
because its immediately preceding `Source` is the setup send.

Proposed later topology:

```text
Original -> Menu -> send-timing -> send-system-setup -> send-display-setup
  \                                      -> send-presentation-setup -> FrameH -> ... -> output
   \-------------------------------------------------------------------^
                                      timing/setup textures -> consumers
                       TimingFeedback -----> Timing
```

The three setup sends are a proposed **initial grouping**, not a claim that
each needs a separate pass. They have different parameter and computation
groups; consolidate or split them only after checking uniform limits, actual
dependencies, and measurements. Each is a small, absolute-size render target
using nearest, exact-coordinate access. All outputs are read only after the
producing pass. A pass cannot read its own current render target: its feedback
is prior state, not same-pass communication.

`Source` and `SourceSize` refer to the immediately preceding pass. Inserting a
small send immediately before an image pass therefore changes both and can
also change any source-relative output scale. `frameh` uses
`Original`/`OriginalSize` for image input rather than the last send.
Keep `frameh`'s 2048 x 2048 output and all
subsequent source-relative and absolute scaling unchanged.

If a later preparation send becomes necessary, explicitly retain the preceding
image using its named pass and matching size uniform, and restore the
consumer's intended output scale. Do not assume its `SourceSize` or
`OutputSize` describes the image it is preparing. Verify alias and feedback
reflection, shader-stage sampler restrictions, allocation, and format support
in the target RetroArch drivers. Preserve existing `CRTLinearFeedback` and
`Phosphor3Feedback` behavior.

## Sends to build

### 1. `Timing` — required

Inputs: profile and mode parameters, original image size, field and subframe
identifiers, region controls, `OriginalFPS`, optional `FrameTimeDelta`, and
`TimingFeedback`. In the target design this is the **only pass** including
the generated timing profile catalog and selecting profile modes. Separate the rate used by
automatic mode rules from `OriginalFPS` used for 525/625 region selection and
regional remapping. An explicit `TIMING_MODE` overrides automatic detection.

Publish a version/validity status and a coherent snapshot containing at least:

- Selected mode and status; original dimensions and resolved region identity
  where required by downstream behavior.
- Current field parity, scan/interlace mode, field and full-frame height,
  exact field rate or sufficient exact clock/field-duration representation,
  pixel and subcarrier clocks, and horizontal frequency.
- Horizontal clock factor, active placement inputs, sync and clamp porch
  geometry, initial subcarrier phase, and any flags needed for the contract.
- Raster pattern and actual exception entries needed to reconstruct line
  starts, not just indices into the generated
  `TIMING_RASTER_EXCEPTIONS` array. The prototype's two PC Engine modes have
  no exceptions, but consumers must not silently misinterpret other profiles.

Derive field-dependent phase with the existing selected-mode virtual-history
semantics; do not replace it with accumulated wall-clock continuity on a mode
switch. Retain the current profile-0 fallback explicitly or mark it unsupported
in the prototype; never imply that its legacy rate is profile-buffered.

Feedback stores the previous selected/candidate mode, estimator state,
confidence or sample count, validity and identifiers needed to detect a new
source field. Initialize and reset on first use, profile/override changes,
source discontinuity, invalid inputs, preset reload and other observed
feedback invalidation. Do not let repeated rendering of one source field bias
the estimate. Verify how the frontend advances feedback and subframe uniforms
before choosing an update rule; if it cannot support one update per source
field, report the limitation rather than assuming it does.

Offer `Auto` (profile preference), `OriginalFPS`, and `FrameTimeDelta` as
automatic-selection sources. Default existing profiles to `OriginalFPS`;
only opt PC Engine into delta after the feasibility gate. Reject or flag
unavailable/non-finite/implausible delta, startup transients, and unreliable
delivery. Define the startup and loss-of-confidence policy explicitly, with a
visible diagnostic; use a stable estimator and hysteresis rather than a single
sample threshold. Measure actual switching latency and false positives.
Whatever the selection source, publish the **profile field rate**, not the
measured delivery rate. Derive subframe field rate from that rate and
`TotalSubFrames`, with count and timing semantics verified in the frontend.

### 2. `SystemSetup` — prototype and proposed expansion

Read `Timing` and system/DSP controls; precompute reusable field-wide pixel
and working-domain quantities. Pack shared values once and use explicit
validity gates. This send covers:

| Consumers | Timing-dependent work to replace |
| --- | --- |
| `frameh`, `sys-sync`, `noise-dac` | Pixel frame width/height, packed length and width, raster descriptor, clock factor, active placement and sync geometry. |
| `sys-ybr-yc3-pixel` | Pixel-domain sampling rate, carrier, initial field phase, PAL/debug selection, packed geometry. |
| `sys-bandlimit-cv` | Pixel and working widths/rates, input/output lengths and packed widths, Gaussian/polyphase filter design. |
| `noise-txrx-dsp` | Working-domain frame geometry, raster descriptor and carrier-present status. |

Actual input/output texture-fit checks remain in the image consumer if their
dimensions are unavailable to this early send. Compute cheap checks locally
from the consumer's real sizes; do not hard-code presumed future framebuffer
dimensions. Move expensive dependent calculations to the send, but keep
uniform-only vertex calculations in vertices where they do not depend on
texture data.

### 3. Display setup and presentation filter

The PC Engine composite prototype inserts `send-display-setup` immediately
before `display-cv`. It reads `Timing` and display/region controls, and writes
a 6 x 1 RGBA32F `DisplaySetup` texture (version 3): version/validity; composite Gaussian
sigma and gain; chroma frequency, horizontal frequency, color-lock state and
tap count; sharpener filter centers and sigmas; sharpener tap counts and gains;
decoder phase, carrier frequency, PAL selection and resolved setup.
`display-cv` reads that payload and the `NoiseTxRx` and `Timing` aliases,
while retaining texture-fit checks against the actual input and output sizes.
Invalid filter gains or tap counts outside the generated cap produce the
same magenta diagnostic as other invalid payloads.
The former implementation remains available as `legacy-display-cv` for
non-prototype presets. Frame width, working geometry, and raster state are
still read from `Timing` by the consumer.

`display-yc-sharpen-amp` reads working geometry from `Timing` and color lock
and filter design from `DisplaySetup`, while checking its own source and
output allocation. The filter-design helper is shared with
`legacy-display-yc-sharpen-amp`, which remains in non-prototype presets.
The debug and crispy bypasses continue to apply display gain and bias.

`display-yc-demod` reads that decoder state and the working raster from
`Timing`; non-prototype presets retain `legacy-display-yc-demod`. The phase
uses the system-carrier phase already published by `Timing`. Current receiver
region choices all follow that carrier; if a future receiver mode selects a
different carrier, the send reports an invalid phase rather than silently
using the wrong one. Decoder PAL and setup still use the regional controls,
and debug PAL remains supported.

`display-clamp-yc` and `display-clamp-ybr` reconstruct their clamp geometry
from `Timing`, including the physical porch end and line-specific placement.
Each checks its own actual source and output allocations and samples its own
source image. Legacy composite and S-Video pipelines use
`legacy-display-clamp-yc` and `legacy-display-clamp-ybr`. The clamp signal
sampling is shared with the legacy shaders; no additional send pass or
sampled-image dependency is needed.

`display-ybr-filter` reconstructs working and output geometry from `Timing`,
including raster exceptions and the exact presentation-capacity check against
its own output size. The output rate is the fixed half-rate of the working
domain, so its double-precision width is derived directly from the published
working width. Kaiser designs remain in the vertex shader because the fixed
working rate and filter controls do not depend on texture data. The existing
component sampling and physical H-sync deskew are shared with
`legacy-display-ybr-filter`, used by non-prototype composite and S-Video
pipelines.

### 4. Presentation timing

Read `Timing` plus presentation/phosphor controls. Provide timing-dependent
state for `framev`, `phosphor-trichrome`, and `beam`: field/interlace and
double-refresh decisions; subframe field rate and timing-dependent phosphor
decay scale; output frame dimensions and active-image placement for beam
geometry. `framev` scaling and `beam` presentation height depend on actual
source/output sizes: derive these cheaply at the consumer, or add a late
preparation pass only if its real image sizes and output scaling are preserved.
The phosphor's colorimetry and decay calculations independent of texture
timing may remain in its vertex shader.

The Timing snapshot publishes both rates. Mode 0 retains the legacy
`OriginalFPS` rate. Each rate has a separate validity flag; invalid rates
are stored as zero, so readers do not depend on NaN surviving render-target
conversion.

The prototype `phosphor-trichrome` reads the subframe rate directly from
`Timing` and applies it to the uniform-only decay parameters in the fragment
shader. Its source image and `Phosphor3Feedback` remain unchanged; bypasses
still pass the source through without reading timing or feedback. Invalid
timing or rate data produces magenta. Regional colorimetry continues to use
`OriginalFPS`. Other pipelines use `legacy-phosphor-trichrome`. A separate
presentation send is not needed merely to copy the published rate; `framev`
and `beam` need no send solely for that purpose.

The prototype `framev` reads field height, full height, interlace, parity, and
field rate directly from `Timing`. It derives vertical scaling from its own
actual output size and retains the original source and `CRTLinearFeedback`
sampling, scanline alpha, double-refresh and subframe behavior. Mode 0 retains
the legacy unbounded frame-count field semantics. Invalid timing data produces
magenta. Other pipelines use `legacy-framev`; both variants share the same
vertical rendering functions.

The prototype `beam` reads timing dimensions, placement and the exact working
width from `Timing`, and derives its presentation size from its own source.
The beam-specific active top preserves legacy placement for odd interlaced
heights, where FrameH's parity-rounded placement can differ. Invalid timing
data produces magenta. Other SD pipelines use `legacy-beam`, and VGA retains
`beam-vga`; all share the same rendering functions. The PC Engine cannot
exercise interlace, so live prototype interlace verification is deferred until
the send path reaches interlaced presets; legacy interlace has been checked.

`special-pce`, `sum-pce`, `sys-cv-amp`, `limiter-yc`,
`display-rgb-amp`, `limiter-rgb`, `crt-linear`, `mask`, `curve`, `color`
and `bezel` do not currently select a timing profile for this graph. They need
no timing send solely because they are in the pipeline. Regional color
selection in `display-rgb-amp` and `color` remains based on `OriginalFPS`,
not `FrameTimeDelta`; their existing uniform-only vertex work can remain.

## Contract and encoding

Introduce a versioned fragment-readable texture layout and contract accessors;
do not expose offsets and packing details throughout consumers. Access using
integer texel coordinates and no interpolation or mipmaps. Gate expensive
setup calculations by output record/texel; different fragments cannot
communicate within a draw, so shared calculations may still execute more than
once. Measure the effect of gating and target size on real GPUs.

Choose representation per value and test its error budget:

- Binary16 can exactly represent the small integer mode, flags and the PC
  Engine line and clock-factor values. It cannot directly preserve arbitrary
  large clock counts, timestamps, full-precision rates or phase.
- For exact binary32/binary64 or large integer values, use a documented
  numeric chunk encoding that survives render-target conversion. For example,
  six nonnegative integer chunks of at most 11 bits fit exactly in half-float
  channels and can carry 64 bits over two RGBA texels. Verify word order,
  signedness, reconstruction and target driver behavior. Never assume
  arbitrary 16-bit float bit patterns, NaNs, or raw bitcasts survive.
- Test boundary-sensitive widths and clock/phase calculations against exact
  profile references before reducing precision. Estimator state also needs
  enough precision that updates do not quantize to zero.

The existing [`raster-mapping.inc`](../shaders/include/raster-mapping.inc)
directly reads the generated exception array, and helpers including
[`clamp.inc`](../shaders/include/clamp.inc),
[`sys-yc-modulate.inc`](../shaders/include/sys-yc-modulate.inc),
[`display-component-filter.inc`](../shaders/include/display-component-filter.inc)
and [`beam-frame.inc`](../shaders/include/beam-frame.inc) have contained
profile operations. Refactor their data interfaces as needed; merely moving
the selection call out of the vertex shader is not enough. Preserve
position-dependent raster math and make exception data accessible without
the generated catalog. The prototype's only remaining catalog users are
`Timing` and the single FrameH shader's legacy fallback; that fallback remains
necessary for presets without a timing send.

## Implementation and verification

1. **Establish baseline.** Generate both current presets into the output
   directory; record pass graph, shader variants, compilation time, GPU timings,
   resource counts and reference images. Capture delivery timing as described
   above. Do not put generated shaders or presets in source history.
2. **Prove the send mechanism.** Add a prototype-only `Timing` pass with a
   fixed/explicit mode and feedback validity marker. Verify actual RetroArch
   reflection, access to self-feedback, tiny float targets, field/subframe
   sequencing, reset, `Original`/`Menu` behavior, and image scaling. This
   isolates topology problems from estimator problems.
3. **Implement and test the snapshot and accessors.** Compare both PC Engine
   modes against JSON-derived reference clocks, field sizes, active placement,
   phase and rate. Test packing round trips, invalid inputs, large frame counts
   and mode switches. Include line boundaries and adjacent samples, exact
   storage/capacity thresholds and the existing profile-0 behavior or an
   explicit unsupported diagnostic.
4. **Build setup sends and migrate consumers in graph order.** Compare each
   output/state against the original implementation before advancing. Check
   source and output dimensions, texture fits, carrier/phase, clamp sampling,
   filter normalization, deskew, interlace/refresh and phosphor feedback.
   Ensure no downstream generated profile or exception array remains.
5. **Add delta detection only after feasibility.** Replay recorded sequences
   with both known mode transitions and unchanged modes; include outliers,
   skipped/duplicated frames, invalid delta, resets, changing sizes and
   subframes. Report false switches, detection latency, and observed mode
   ambiguity. Test `Auto`, forced source, explicit mode and independent region
   selection. A trace that contains no reliable signal is an explicit
   unsupported case, not a successful detection test.
6. **Compile and run.** Compile/link vertex and fragment stages for normal,
   debug and applicable option variants; run targeted contract, timing,
   geometry, clamp, filter and preset-generation tests. Validate both presets
   in RetroArch, including feedback and menu parameters. Compare output to the
   baseline at both modes, with no unexplained image or timing differences.
7. **Measure and decide.** Compare cold/warm shader compilation, GPU pass
   timings, total frame time, texture fetches, memory, synchronization and
   resource/descriptor limits. Record actual target GPU/driver/frontend and
   shader settings. Keep or merge sends only when their benefits justify their
   costs; document any functional limitations before enabling the prototype
   by default.
