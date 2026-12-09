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
existing presets available until the prototype is proven. Preserve the single
pixel-domain `frameh` shader; do not introduce a `frameh` variant.

## Baseline and feasibility gate

The current generated preset has 27 passes: the generated menu and 26 image
passes. The relevant graph is defined by
[`sys/pce-cv.json`](../presetdata/pipelines/sys/pce-cv.json),
[`disp/crt-cv-sd.json`](../presetdata/pipelines/disp/crt-cv-sd.json), and
[`misc/post.json`](../presetdata/pipelines/misc/post.json). The system parameter
set selects timing profile 6.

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

Proposed initial topology:

```text
Original -> Menu -> Timing -> SystemSetup -> DisplaySetup -> PresentationSetup
              \                                                   |
               +-----------------------------> FrameH -> ... -> output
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
also change any source-relative output scale. The topology puts sends before
`frameh`, which must use a named image input and its corresponding size rather
than the last send. The requested candidate is `Original`/`OriginalSize`.
However, the current menu is an `R8G8B8A8_UNORM` pass: bypassing `Menu` may
change input quantization or color behavior. Compare against `Menu` on actual
formats and retain the intended image semantics explicitly rather than
assuming the two are equivalent. Keep `frameh`'s 2048 x 2048 output and all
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
`TimingFeedback`. This is the **only pass** including the generated timing
profile catalog and selecting profile modes. Separate the rate used by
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

### 2. `SystemSetup` — proposed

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

### 3. `DisplaySetup` — proposed

Read `Timing` and display/DSP controls; provide common working-domain
geometry and display-specific precomputations:

| Consumers | Timing-dependent work to replace |
| --- | --- |
| `display-cv` | Working frame width/length, carrier lock and receiver frequency, horizontal frequency, bandpass sigma, taps and gain. |
| `display-clamp-yc`, `display-clamp-ybr` | Shared `ClampState`: raster and sync/porch geometry, working width, active placement, guard and porch limits. Retain consumer-specific texture-fit checks. |
| `display-yc-sharpen-amp` | Sample rate, frame geometry, carrier lock and sharpness filter/tap/gain design. |
| `display-yc-demod` | Working geometry, decoder PAL, carrier/lock, initial phase and horizontal frequency. |
| `display-ybr-filter` | Working/output frame widths and lengths, deskew inputs, output rate and Kaiser/polyphase filter design. Preserve exact presentation-capacity checks using actual consumer dimensions. |

The two clamp stages can share the timing-derived state, not the sampled image
or their stage-specific source dimensions. Debug and compile-time options
must produce the same state and bypass behavior as the original consumers.

### 4. `PresentationSetup` — proposed

Read `Timing` plus presentation/phosphor controls. Provide timing-dependent
state for `framev`, `phosphor-trichrome`, and `beam`: field/interlace and
double-refresh decisions; subframe field rate and timing-dependent phosphor
decay scale; output frame dimensions and active-image placement for beam
geometry. `framev` scaling and `beam` presentation height depend on actual
source/output sizes: derive these cheaply at the consumer, or add a late
preparation pass only if its real image sizes and output scaling are preserved.
The phosphor's colorimetry and decay calculations independent of texture
timing may remain in its vertex shader.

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
and [`beam-render.inc`](../shaders/include/beam-render.inc) currently call
profile operations. Refactor their data interfaces as needed; merely moving
the selection call out of the vertex shader is not enough. Preserve
position-dependent raster math and make exception data accessible without
the generated catalog. Only `Timing` should include the generated profile
data in the prototype graph.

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
