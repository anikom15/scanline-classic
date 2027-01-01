# Filter Tap Automation Discussion

Filter tap use cases are separated by domain

## Thresholds

Use FILTER_THRESHOLD_ANALOG and FILTER_THRESHOLD_DIGITAL from
`shaders/include/common.inc`.  Any thresholds outside of this, for truncation purposes,
are considered invalid and should be flagged. MAX_TAPS are calculated
from these thresholds using the design sampling rates and work case
parameter values (within UI range) of each filter design.  Boundary
shaders should be considered part of their output domain.

Presets using rates above reference are valid, but consider impact
of truncation and revise criteria as necessary.

## Pixel clock domain

Use a reference design of 64 MHz which corresponds to a working line
width of 4096.  The boundary shader here is `sys-bandlimit.slang`
which inputs data from the pixel clock domain but outputs data in the
System DSP domain.

### Current Shaders

`sys-bandlimit.slang` - pixel-clock input to System DSP output. This boundary
pass uses the pixel-clock reference rate for its filter cap and validates both
the pixel-domain source and System DSP destination allocations.

## System DSP domain

Use a fixed 32 MHz SD working rate. The boundary shader here is one of
`display-*-filter.slang` which outputs data in Display DSP domain.
Working fields use 1024 by 1024 packed textures; `sys-bandlimit.slang`
checks both the pixel-domain source and working-domain destination.

### Current Shaders

`sys-bandlimit.slang` - Gaussian or BW polyphase lowpass
`sys-ybr.slang` - Gaussian or BW lowpass; the shared design procedure is in
`shaders/include/sys-component-filter.inc` and is transported by
`send-system-component-setup.slang`
`sys-yc-filter-design.inc` - Gaussian or BW luma/chroma designs and Y trap,
transported by `send-system-yc-filter-setup.slang`
`sys-yc-chroma-filter.slang` - Gaussian or BW chroma bandpass and Y trap sampling
`sys-yc-luma-filter.slang` - Gaussian or BW lowpass sampling on Y
`display-cv.slang` - Gaussian notch/bandpass and line-comb separation
`display-yc-demod.slang` - PAL simple, delay-line, or adaptive chroma decoding
`display-yc-sharpen-amp.slang` - dual Gaussian luma bandpass enhancement and YBR amplification
`sys-cv-rf-iq.slang` / `display-cv-rf-iq.slang` - half-rate RF-envelope conversion and coherent demodulation
`sys-iq-filter.slang` / `display-iq-filter.slang` - complex RF-envelope channel filters

The chroma-filter tap cap also covers the trap filter's 0.3 MHz minimum
prototype width.

The system lowpass designs share Gaussian gain and Butterworth cutoff and
prewarped-coefficient calculations in `shaders/include/lowpass.inc`, while retaining their separate guards,
tap limits and delay handling.

The `rgb-ybr-cv-iq` pipeline uses `sys-cv-rf-iq`, TX filtering,
`noise-txrx-iq`, RX filtering and `display-cv-rf-iq`. The conversion anti-aliases the
32 MHz composite stream before forming a real 16 MHz envelope; reconstruction
interpolates its in-phase component. Both use a halfband derived from the
generated Hilbert window. The RF filters use Hamming-windowed complex FIRs
whose taps are generated per RF channel in `out/shaders/include/rf-taps.inc`
by `scripts/rf_taps.py`; the shaders only read the tables. The channel follows
the active timing and region:

| Channel | Regions | Upper edge / roll-off (MHz) | Vestige edge / roll-off (MHz) |
| --- | --- | --- | --- |
| M/N | 525-line, 625 N | 4.2 / 0.55 | 0.75 / 0.5 |
| B/G | 625 B, G | 5.0 / 1.066 | 0.75 / 0.5 |
| H | 625 H | 5.0 / 1.066 | 1.25 / 0.5 |
| I | 625 I | 5.5 / 1.25 | 1.25 / 0.5 |
| D/K | 625 D/K | 6.0 / 0.57 | 0.75 / 0.5 |

Vestige widths follow ITU-R BT.470, with the -20 dB point about 0.5 MHz past
each vestige edge. Each kernel stores only offsets 0 through the half length:
the real part is even and the imaginary part odd, so mirrored samples share one
tap. The TX input is real and the RX output keeps only its real part, so each
pair costs two multiplies. Tracking is linear in the taps, so each consumer tap
is stored as a base plus a shelf term, with a per-channel gain renormalization.
The TX filter mode is consumer (default), broadcast or legacy. Consumer and
legacy are asymmetric bandpasses with an upper-sideband shelf 0.15 MHz above
the vestigial edge. This preserves carrier gain while compensating chroma
attenuation for the NTSC and PAL RF parameter sets. Consumer uses the causal
Chebyshev-II design below; legacy uses the centered Hamming taps. Tracking
controls shelf strength from 0% (unboosted bandpass) through 50% (default
compensation) to 100% (extra boost); broadcast and RX ignore it. Broadcast
(VSB) mode retains the upper sideband at twice the carrier gain and the lower
vestige at carrier gain.
The RX filter is always an asymmetric bandpass. Edges are the half-gain
frequencies relative to the picture carrier, and roll-offs are transition
widths. Both stages share the channel. Invalid timing or region selections and
undersized textures produce magenta.
The intermediate textures carry only what the next stage reads: the TX input
and RX output are single-channel, and the TX and noise outputs are I/Q pairs.
The consumer TX Chebyshev-II filter uses independently designed upper
and lower edges (55 dB design, 0.5 dB at the passband edge) and a causal
tracking approximation. The modest order limits passband group-delay
dispersion, which otherwise smears the causal impulse response. A cascade of
three complex first-order all-pass sections, fitted per channel at 50%
tracking, flattens the group delay from 0.25 MHz inside the vestige edge to
0.75 MHz inside the upper passband edge. That removes the pre-edge step dip
while the band edges stay dispersed, so their ringing trails the edge. The
all-pass is normalized to unit real carrier gain. Its impulse responses are simulated at build time and baked as
a causal FIR per channel, truncated where the worst-case tail's L1 norm falls to
the analog threshold. The generator fails unless every channel keeps that
rejection at 0%, 50% and 100% tracking. Missing frame-start history is zero.
Its phase-correcting raster advance uses lookahead and fractional
interpolation, so the overall output is not strictly causal; the advance is
the color-phase-correct position nearest the low-frequency luma group delay.
The vertex stage computes the advance and interpolation weights from the baked
taps.

## SD Display DSP domain

SD output is fixed at 16 MHz. The Kaiser tap caps use the 32 MHz input
sample rate because the filter taps are evaluated on the working grid.
The separate VGA path uses the pixel clock as its input rate and accepts an
output rate, defaulting to the pixel clock when set to zero. SD presentation
targets are 2048 by 512 texels.
The display resamplers check both their packed input and the actual line
lengths and field height against their output allocation; undersized textures
produce magenta.

### Current Shaders

`shaders/include/display-ybr-filter.inc` - Kaiser polyphase lowpass
`shaders/include/display-rgb-filter.inc` - Kaiser polyphase lowpass

The Kaiser designs use a minimum effective transition width of 0.5 MHz.
If the requested stopband is less than 0.5 MHz above the cutoff, the
design preserves the cutoff and uses an effective stopband of cutoff +
0.5 MHz; the requested parameter is not changed.
The component, S-Video, and RGB designs share Kaiser tap-count and gain
calculations in `shaders/include/window.inc`; their cutoff and gain guards remain distinct.
At the default RGB settings the filter attenuates the 8 MHz output Nyquist
frequency by about 46 dB.

## Arcade display domains

The JAMMA medium and high RGB pipelines, `disp/crt-rgb-med` and `disp/crt-rgb-hi`,
resample from the working rate of the content's class to the monitor's output rate:
48 to 24 MHz for medium, and 64 to 32 MHz for high. The SD pipeline is 32 to 16 MHz.
The working rate is 32, 48 or 64 MHz by class, and `p / q` is the ratio of
the nominal rates, not of the two line widths.

- The RGB filter maps output index `i` to input position `i * p / q` in integer
  arithmetic, for ratios 1, 4/3, 3/2 and 2 (with a shift for 1). Any other ratio is
  rejected by `display_fixed_sample_position()`.
- The filter cutoffs belong to the monitor preset: SD 6.5 / 8 MHz, medium 9.75 / 12 MHz,
  and high 13 / 16 MHz (cutoff / stopband). Each arcade preset sets them.
- The generated `DISPLAY_RGB_FILTER_MAX_TAPS` is 143, from the 32 MHz display reference.
  The medium and high pipelines run above that reference rate, as the note at the top of
  this file allows. At the cutoffs above, the plan's analysis needs at most 49 taps, so
  the cap holds. Only a very narrow transition set in the menu would reach it at 48 or 64 MHz.
- Filter outputs are 2048 by 512 texels for SD and medium, and 2112 by 1125 for high. The
  high filter is wider than 2048 because low-res content at 32 MHz has up to 2052 samples
  per line after rounding.

## Build-time generation

`build.py` calculates and reports the worst-case tap caps before packaging.
It generates `out/shaders/include/filter-taps.inc` from the reference rates, UI parameter
ranges, common truncation thresholds and shader design constants, and
`out/shaders/include/rf-taps.inc` and `out/shaders/include/rf-cheb-taps.inc`
from the fixed RF channel table. The receiver does not include the
transmitter-only Chebyshev tables. The build
rejects unrecognized truncation thresholds in the in-scope Gaussian and
Butterworth designs. Run
`python scripts/generate_filter_taps.py` to regenerate the output include separately.
Keep the generator's filter equations in sync with the shader implementations.
The caps do not guarantee the same truncation threshold at rates above the
reference rates.

The sharpener operates on demodulated, clamped YBR. It runs between
`display-clamp-ybr` and `display-ybr-filter` in the `crt-cv-sd` and `crt-yc-sd`
pipelines. Its zero-phase luma filters require no chroma delay. Its
fixed 3 MHz and 8 MHz emphasis peaks can alias at working sample rates below
twice the peak frequency.

The composite prefilter also operates at the working rate, before chroma
demodulation and display-rate conversion. Its notch and bandpass widths are
full widths around the subcarrier; their attenuation settings describe the
Gaussian prototype at half that width. The simple comb mode uses fixed weights.
Adaptive comb mode blends luma toward the notch result according to sample
correlation while taking chroma from the comb pair. Notch/bandpass results are
also computed for notch mode and the adaptive luma fallback.

## Out of Scope Shaders

Other shaders are not yet integrated into New DSP, so will not be
considered for now.