# Rendering Pipeline Outline (Famicom Canonical Example)

Copyright (c)  2026  W. M. Martinez.

Copying and distribution of this file, with or without modification,
are permitted in any medium without royalty provided the copyright
notice and this notice are preserved.  This file is offered as-is,
without any warranty.

This document maps the archived `professional/famicom.slangp` pipeline to the HDR-programming workflow language from the Slang specification. Its preset data and older downstream composite/RF stages are now in `presetdata_legacy/` and `shaders_legacy/`:

`direct processing -> direct display processing -> eotf -> linear light processing -> presentation -> inverse eotf/encoding`

The goal is to make stage boundaries explicit so SDR/WCG/HDR variants remain predictable and maintainable.

## Pixel-domain storage contract

`frameh` flattens the clock-domain raster in time order and packs it left to
right into a texture. With `N = ceil(frame_width * field_height)` samples,
the packed width is `2^ceil(log2(sqrt(N)))` and the occupied height is
`ceil(N / packed_width)`. The allocation can be larger than these dimensions;
its width does not change the packed stride. For example, 357,386 samples
occupy 1024 by 350 texels and fit in a 1024 by 512 power-of-two allocation.
An undersized pixel-domain allocation produces magenta.

`sys-bandlimit` reads this packed pixel stream and emits the existing
line-aligned DSP-domain raster. Its output allocation must therefore be sized
for the DSP line width and field height, not the packed input dimensions.
The pixel and DSP Tx/Rx noise passes read the packed signal directly. At each
sample they evaluate causal differences with stage bounds `1, 2, 4, ...` samples,
clamping history to the start of the field. Line-aligned interpolation blends
the two most recent stage anchors before their magnitudes are summed with
weight `1 / (LOD + 1)`. This adds up to one span of delay and never reads a future
sample. The quality setting counts the base span plus up to 20 larger spans
(11 stages by default), stopping at the first nominal span covering the field.
No delta pyramid or raster resampling is required. On the RF IQ-domain variant,
rectified DeltaV magnitudes receive a deterministic frame/subframe-seeded
random polarity before feedback and crosstalk are added. This keeps the RF
noise zero-mean in expectation instead of lifting signal DC; the pixel-, DSP-,
and trace-domain variants retain their existing nonnegative magnitudes. RF
feedback and crosstalk use separate `RF_TXRX_NOISE_*_DB` parameters; the
pixel- and DSP-domain variants continue to use `TXRX_NOISE_*_DB`.

Pixel- and DSP-domain Tx/Rx builds default to lower-biased triangular
stochastic spans. With `OPTION_DEBUG`, `TXRX_NOISE_SAMPLING` selects fixed
spans (0), uniform stochastic spans (1), or lower-biased triangular stochastic
spans (2, default).
For LOD `k > 0`, each output sample independently selects an integer span in
`(2^(k-1), 2^k]`; LOD 0 remains one sample. The triangular distribution is
formed by taking the minimum of two uniforms before quantizing to integer
spans. Its probability decreases linearly from the lowest allowed span to the
highest. The selected span controls both the causal differences
and the line-aligned interpolation grid, so stochastic modes do not retain
the fixed mode's coherent grid across adjacent samples. The signed debug view
uses the same sampling mode.

Random seeds include the sample index, LOD, and integer
`FrameCount * TotalSubFrames + CurrentSubFrame - 1`. RetroArch's subframe
uniforms provide a fresh realization on each shader subframe without
converting the frame count to a float. Hosts without subframes use one tick
per frame (zero/unset subframe uniforms are treated as one subframe).
The sampling behavior applies to both pixel- and DSP-domain Tx/Rx passes.

The pixel-domain `noise-trace` pass uses the same causal stages for feedback
and PCB trace crosstalk, but disables stochastic span selection. Its
`TRACE_NOISE_SAMPLING` setting chooses the fixed, uniform, or lower-biased
triangular distribution; the pass uses that distribution's exact mean span
deterministically. Adjacent RGB traces couple at full strength and the
outer R/B pair at half strength; sync in alpha is passed through unchanged.
`TRACE_LAYOUT` selects RGB, RGBY, or RGBX. RGBY adds unfiltered Rec. 601 luma
as a source; RGBX adds the subcarrier with the YC encoder's distorted-carrier
harmonics up to the pixel-domain Nyquist frequency. The fourth trace couples
to B, G, and R at 1, 1/2, and 1/3 strength, respectively.
`TRACE_NOISE_SAMPLING` selects the span distribution independently of the
Tx/Rx pass.

To migrate DSP-domain shaders to packed storage later, derive the packed
width from their own sample count at the working or output sample rate, use
that width for sample-index/texture-coordinate conversion, and retain the
timing-derived raster width separately for line phase, sync, and presentation.
Update resamplers and neighborhood sampling together; do not use texture width
as the signal line width. DSP-domain shaders remain line-aligned. Other older
consumers of `frameh` that bypass
`sys-bandlimit` also require migration to understand the new layout.

## Compact diagram (at a glance)

```text
Input
  │
  ├─ Stage 0 (control plane): menu/passthrough
  │    Pass 0: menu-famicom-sdr
  │
  ├─ 1) Direct processing (signal-domain transport + decode)
  │    Pass 1..9: frameh → famicom-special → filter → composite-iq → iq-filter
  │               → iq-noise → iq-demod → composite-prefilter → composite-demod
  │
  ├─ 2) Direct display processing (display-side analog conditioning)
  │    Pass 10..11: display-rgb-bandlimit → limiter
  │
  ├─ 3) EOTF (virtual display linearization)
  │    Pass 12: crt-linear
  │
  ├─ 4) Linear light processing (optical/display-physics domain)
  │    Pass 13..17: framev → phosphor-trichrome → beam → mask → curve
  │
  ├─ 5) Presentation (tone/gamut policy)
  │    Pass 18: color
  │
  └─ 6) Inverse EOTF / encoding (output contract)
       Pass 19: bezel → Backbuffer (SDR R8G8B8A8_UNORM)
```

### Variant overlay (SDR vs WCG vs HDR)

Stages **1–4** are shared (`direct processing -> direct display processing -> eotf -> linear light processing`).
Only the presentation/output tail changes:

```text
Shared trunk (passes 1..17)
  ↓
Stage 5: Presentation policy
  ├─ SDR: tone/gamut fit for Rec.709 SDR target
  ├─ WCG: tone/gamut fit for wide-gamut container (for example BT.2020 / P3)
  └─ HDR: tone/gamut policy for HDR headroom (may be reduced/conditional)
  ↓
Stage 6: Output encoding contract
  ├─ SDR path: inverse EOTF / gamma-referred SDR encode -> R8G8B8A8_UNORM backbuffer
  ├─ WCG path: wide-gamut SDR-style encode (target-dependent)
  └─ HDR path: HDR10 PQ encoding according to final-pass format contract
```

## Why this stage model

A large preset chain is easier to reason about when each operation is assigned to a physical model:

- **Signal model**: source and transport electronics (voltage-domain behavior).
- **Display signal model**: display-side analog conditioning before light emission.
- **Virtual display EOTF**: conversion from display-referred signal to linear light.
- **Light model**: optical/light-domain behavior where energy-like operations are stable.
- **Presentation model**: fit linear working data to output target limits.
- **Output encoding contract**: final transfer-function/output-format write to backbuffer.

At the project level, this structure is a deliberate tradeoff: it keeps the expensive signal and display-physics modeling stable across presets, while limiting SDR/WCG/HDR differences to the presentation/encoding tail. That reduces maintenance churn and keeps variant generation predictable even as output targets evolve.

Terminology mapping to Slang HDR programming is intentional: this document's **direct processing + direct display processing** corresponds to Slang Stage 1 real-world signal modeling, **eotf** corresponds to the virtual display EOTF transition, **linear light processing** corresponds to Slang Stage 2, and **presentation + inverse eotf/encoding** corresponds to Slang Stage 3 plus presentation encoding.

For this project, HDR output terminology is **HDR10 only**. In practice, that means the HDR endpoint is treated as **HDR output (PQ encoding)** under the final-pass output contract, rather than scRGB.

This follows the Slang guidance that complex pipelines should keep conversions intentional and isolate presentation/encoding near the end of the chain.

## Pass-to-stage crosswalk for `famicom.slangp`

### Stage 0: Parameter/menu plumbing (control plane)

- **Pass 0**: `menu-famicom-sdr.slang`
- Purpose: parameter ordering and UI exposure only (passthrough data path).

### 1) Direct processing (signal-domain transport + decode)

Treat source as normalized video signal levels, then model console/transport/decoder behavior.

The system Y/C modulator injects carrier leakage into both U and V before their
respective chroma coefficients are applied. The injected component is normalized
by the U/V coefficient magnitudes so its dB setting specifies the combined
fundamental amplitude relative to unit voltage. It follows the selected carrier
shape and PAL line alternation.

- **Pass 1**: `frameh.slang` (horizontal framing in signal path)
- **Pass 2**: `famicom-special.slang` (Famicom output waveform synthesis)
- **Pass 3**: `filter.slang` (Famicom filter + DPD behavior)
- **Pass 4**: `composite-iq.slang` (analytic composite baseband extraction)
- **Pass 5**: `iq-filter.slang` (VSB/IQ channel shaping)
- **Pass 6**: `iq-noise.slang` (AWGN/ghost/impulse/jitter injection)
- **Pass 7**: `iq-demod.slang` (IQ demod back to baseband)
- **Pass 8**: `cv-prefilter.slang` (Y/C separation prefilter)
- **Pass 9**: `cv-demod.slang` (CV decode to display RGB-like signal)

**Physical model rationale**: this stage emulates transmission, modulation, noise, and decoder electronics before any light-domain assumptions are made.

### 2) Direct display processing (display-side analog conditioning)

Model the display electronics that condition decoded RGB before light conversion.

In S-video display pipelines, clamp B-Y and R-Y after Y/C demodulation and
before `display-ybr-filter`; the filter then deskews and converts to RGB.

- **Pass 10**: `display-rgb-bandlimit.slang` (display RGB amp/bandlimit/cutoff)
- **Pass 11**: `limiter.slang` (voltage limiter + sharpness + colorimetry controls in display-signal context)

**Physical model rationale**: these are still signal-domain operations (gun-drive preparation and safety/rolloff behavior), not optical light transport.

### 3) EOTF (virtual display linearization)

Move from gamma/display-referred signal domain into linear-light working data.

- **Pass 12**: `crt-linear.slang` (BT.1886-style linearization and luminance mapping)

**Physical model rationale**: this is the explicit **virtual display EOTF** boundary. After this pass, subsequent blending/reconstruction should be treated as linear-light operations.

### 4) Linear light processing (optical/display-physics domain)

Operate in linear YrYgYb/light domain for physically meaningful compositing and reconstruction.

- **Pass 13**: `framev.slang` (vertical framing/zero-stuffing; linear-domain raster handling)
- **Pass 14**: `phosphor-trichrome.slang` (phosphor decay/persistence)
- **Pass 15**: `beam.slang` (beam spot/geometry/resample)
- **Pass 16**: `mask.slang` (aperture/slot/shadow mask simulation)
- **Pass 17**: `curve.slang` (curvature warp/filtering in linear space)

**Physical model rationale**: these stages represent beam-light emission, phosphor response, and screen optics where linear-light math reduces brightness and halo artifacts.

### 5) Presentation (target fitting: tone/gamut policy)

Fit linear working data into the intended output-referred target.

- **Pass 18**: `color.slang`
  - tone-map policy selection
  - gamut mapping/compression policy
  - SDR-target color conversion

**Physical model rationale**: this is where the image is prepared for the delivery target (SDR in this preset), consistent with Slang’s presentation stage guidance.

### 6) Inverse EOTF / encoding (final output contract)

Encode for output and write final backbuffer-compatible result.

- **Pass 19**: `bezel-sdr.slang`
  - output-stage bezel/glow composition
  - final SDR output write (`R8G8B8A8_UNORM` target contract)

**Physical model rationale**: final pass behavior is tied to the output transfer-function contract and backbuffer format. In SDR presets this is gamma/sRGB-referred output; in HDR variants this stage family maps to HDR10 (PQ) contracts.

## Practical design implications

- Keep **Stages 1–4** largely target-agnostic so the same signal/optical model can feed SDR/WCG/HDR variants.
- Keep **Stages 5–6** target-specific (SDR vs WCG vs HDR), minimizing churn when output policy changes.
- Treat EOTF and encoding boundaries as explicit, single-responsibility transitions to avoid hidden gamma mistakes.
- Validate final behavior against output-format expectations for the final pass/backbuffer path.

## Notes for HDR/WCG variants

The same stage topology applies to WCG/HDR presets; only presentation/encoding policy changes:

- **WCG**: wider gamut target fit before final encoding.
- **HDR (HDR10 PQ path)**: presentation may reduce or skip tone/gamut operations depending on headroom, then encode according to the selected final-pass format contract.

This is the main reason to keep early/mid passes in a stable signal/linear-light structure and defer output-specific decisions to the final stages.
