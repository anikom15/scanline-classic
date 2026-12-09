# Parameters Cheatsheet

Copyright (c)  2025-2026  W. M. Martinez.

Copying and distribution of this file, with or without modification,
are permitted in any medium without royalty provided the copyright
notice and this notice are preserved.  This file is offered as-is,
without any warranty.

A quick reference to common parameters across Scanline Classic presets and shaders. Values shown are typical ranges.

For saved presets using the previous setup and colorimetry numbering, migrate
`DECODER_SETUP` and `ENCODER_SETUP` values 0/1/2 to 1/2/0, and
`COLORIMETRY_PRESET` values 0/1/2/3/4/5 to 1/2/3/4/5/0.

## User Settings

Represents controls accessible to an end user.

### Common Controls

  * USER_PICTURE - Picture (%): Display 'Picture' or 'Contrast' control

  * USER_BRIGHTNESS - Brightness (%): Display 'Brightness' or 'Black level' control

  * USER_SHARPNESS - Sharpness (%): Controls the mixing amount for a twin-peak sharpening circuit

### Video Controls

  * USER_COLOR - Color (%): Controls saturation, can be calibrated with blue toggle

  * USER_TINT - Tint (°): Controls tint, can be calibrated with blue toggle; should be set to 0 for PAL

  * USER_MONOCHROME - Monochrome toggle (off, standard, sepia): For composite, S-Video, and YPbPr inputs, standard outputs the decoded luma equally on RGB; sepia converts YIQ with that luma, I = 0.33 × Y, and Q = 0 to RGB. The control is applied after component gain, bias, and monitor-mode selection, before the RGB limiter and amplifier. The full component-stage debug bypass bypasses it.

### Professional Controls

  * USER_GAMMA - Gamma (0.1): Adjusts the relative gamma by 0.1 increments

  * USER_H_SIZE - Horizontal size (%): Adjusts electronic display width

  * USER_V_SIZE - Vertical size (%): Adjusts electronic display height

  * USER_H_POS - Horizontal position (%): Adjusts horizontal center

  * USER_V_POS - Vertical position (%): Adjusts vertical center

  * USER_BLUE_ONLY - Blue toggle (off, on): Sets the display to output only the blue channel for color calibration

  * USER_UNDERSCAN_TOGGLE - Underscan toggle (off, on): Shrinks the picture, allowing the user to see the overscan region

## Output Settings

Controls the presentation of the simulated display on the output display.

### Curvature

  * ZOOM - Viewport zoom (%): Zooms or shrinks the curved display

  * SCREEN_FOCUS - Focus (%): Controls the sharpness of the curvature filter; 50% is recommended

### Tone Mapping

Tone-mapping policy is configured globally in `config/options.cfg` using:
`OPTION_OUTPUT_TONEMAP_TYPE` and `OPTION_OUTPUT_VIEWING_ENVIRONMENT`.

### Color Correction

Output-adaptation policy is configured globally in `config/options.cfg` using:

  * OPTION_OUTPUT_CHROMATIC_ADAPTATION - Chromatic adaptation (off, LBrad, Z-L, Brad): Selects the technique for translating the source white point to the display white point; Linear Bradford or Zhang-Li is generally recommended

  * OPTION_OUTPUT_ADAPTATION_LEVEL - Adaptation Level (Z-L only): Controls how strongly the Zhang-Li adaptation model is applied; only used when Z-L is selected above

  * OPTION_OUTPUT_GAMUT_COMPRESSION - Gamut mapping (off, basic, Luv, IPT): SDR only; selects the technique for translating out-of-gamut colors to the display gamut; Luv is a good quality default, while off/basic are faster; IPT is an alternative to Luv that better maintains blue hues at the cost of saturation

  * OPTION_OUTPUT_GAMUT_SELECT - Output gamut (BT.709, BT.2020, DCI-P3): Selects the target output gamut container for SDR/WCG operation

  * OPTION_OUTPUT_COLOR_BIT_DEPTH - Output color bit depth (8, 10): Selects SDR output dither target bit depth in the final bezel/output stage. Output dither is TPDF with a range of ±1 output LSB; output is clipped afterward.

### Bezel

  * VIEWPORT_H_POS - Viewport horizontal position: Adjusts horizontal center of the viewport relative to the final display

  * VIEWPORT_V_POS - Viewport vertical position: Adjusts vertical center of the viewport relative to the final display

  * BEZEL_ZOOM - Bezel zoom: Scales the bezel artwork independently of the viewport; useful when matching a larger or smaller cabinet opening

  * BEZEL_GAIN - Bezel gain (dB): Adjusts brightness of the bezel

  * BEZEL_BIAS - Bezel bias (IRE): Adjusts black level of the bezel

### Glow

  * GLOW_WEIGHT - Glow weight: Adjusts the mixing amount of glow upon the bezel

  * USE_MIPMAPPING - Use mipmapping for glow (non-D3D only): Uses mipmap sampling for smoother glow accumulation on supported backends; usually best left on when available

  * GLOW_TEMPERATURE - Glow color temperature: Adjusts bias toward or away from blue; generally, white light appears bluer as it diffuses

  * GLOW_DIFFUSION - Glow diffusion (low, medium, high): Adjusts how diffuse the glow sampling will be; increasing it impacts performance

  * GLOW_RADIUS_PERCENT - Glow radius: Affects radius of sample steps for the glow

  * GLOW_COMPRESSION - Glow saturation: Lowering this value reduces the saturation of the glow, simulating how light becomes white as it mixes

  * GLOW_DITHER - Glow dither (dB): Adds dithering to large glow gradients to reduce banding; stronger dither can be helpful on low-bit-depth output paths

  * GLOW_FALLOFF - Glow falloff: Increasing this value causes the glow to darken more rapidly as it spreads away from the viewport

  * EDGE_GUARD_PERCENT - Glow edge margin: Reserves space near the viewport edge so the glow does not clip or sample too aggressively at the border

## Service Settings

Represents controls available either through the service menu, from the back of the unit, or otherwise practically possible for a technician to adjust.

### Region Selection

  * REGION_SELECT_525 - 525-line region (0 auto, 1 NTSC-J, 2 NTSC-M, 3 PAL-M): Selects the regional standard for 525-line sources

  * REGION_SELECT_625 - 625-line region (0 auto, 1 PAL-G, 2 PAL-I, 3 PAL-B, 4 PAL-H, 5 PAL-N, 6 PAL-D/K): Selects the 625-line display and RF standard; PAL-N has a distinct display chroma carrier

  * OPTION_DEFAULT_REGION_525, OPTION_DEFAULT_REGION_625 - Compile-time defaults for the region selectors; runtime selector values override these defaults

  If PAL-M or PAL-N system timing is unavailable, the system uses NTSC-M or
  PAL-G timing respectively. Composite and S-Video displays follow the source
  carrier when it is within 1 kHz of the selected region's nominal frequency;
  otherwise they output monochrome. This approximates color-burst lock.

### Geometry

  * UNDERSCAN - Underscan (%): The amount of extra space to display when the underscan mode is enabled

  * BEAM_FOCUS - Beam focus (%): Adjusts sharpness of the beam spot

  * S_CORRECTION_H - Horizontal S-correction (%): Electronic polynomial geometry correction

  * S_CORRECTION_V - Vertical S-correction (%): Electronic polynomial geometry correction

  * TRAPEZOIDAL_CORRECTION - Trapezoidal correction (%): Can be used to correct for pincushion, relative to the electronic picture

  * CORNER_CORRECTION - Corner correction (%): Tucks in the corners without affecting other parts of the screen

  * MAGNETIC_CORRECTION - Magnetic correction (%): Used to correct for pincushion, relative to the physical screen

### Scan Raster

  * DOUBLE_REFRESH - Double refresh rate (off, 625-line only, all systems): Selects whether to eliminate interlace flicker. Value 1 applies to sources at or below 55 Hz; value 2 applies to all sources. Uses subframes when available.

  * SCANLINE_BLANK_WEIGHT - Blank scanline weight (%): Controls how much blank scanlines are darkened. Simulates how different beam spot sizes and TVL can affect blank scanline visibility

  * DEBUG_ZERO_SCANLINE_BLANK_WEIGHT - Force blank scanline weight to zero: In debug mode, disables scanline darkening without changing the configured weight. Interlace feedback behavior remains unchanged.

### S-Video Input

The Y/C input clamp removes DC from luma, including its embedded sync, without
changing chroma. It uses the same porch sampling as the SD RGB clamp
described below. The clamp targets zero regardless of setup.

  * CLAMP_YC_BYPASS - With `OPTION_DEBUG`, bypass the Y/C clamp. Undersized textures and packed padding retain their normal handling.

  * CLAMP_YC_HORIZONTAL_SAMPLES - With `OPTION_DEBUG`, set the maximum adjacent samples per horizontal estimate from 1 to 32. Defaults to 16; narrow windows use fewer.

  * DECODER_SETUP - Setup (auto, off, on): Auto enables setup only for NTSC-M; NTSC-J, PAL-M, and 625-line regions do not use setup. When enabled, the decoder compensates for setup's reduced signal amplitude; the clamp removes the pedestal.

  * PAL_DECODER_MODE - PAL Decoder Mode (simple, delay-line, adaptive): Selects the PAL line decoding method. The decoder follows the system timing profile, or the source refresh rate for legacy systems; `DEBUG_PAL` forces PAL phase alternation in debug mode.

  * BW_MODE - Monitor mode (off, BW, Y, C, Y+C): Used for calibration; the technician connects the S-Video cable to a breakout and remixes: BW displays a composite-like sum, Y displays the luminance only, C displays the chroma, Y+C displays both as separate channels

  * DISPLAY_BANDWIDTH_Y - Display bandwidth Y (MHz): Frequency response of the luminance channel in the display decoder path

  * DISPLAY_BANDWIDTH_C - Display bandwidth C (MHz): Frequency response of the chroma channel in the display decoder path

  * DISPLAY_CUTOFF_ATTEN_Y - Display cutoff attenuation Y (dB): Cutoff slope strength for the luminance channel

  * DISPLAY_CUTOFF_ATTEN_C - Display cutoff attenuation C (dB): Cutoff slope strength for the chroma channel

### Composite Input

Composite input is separated into luma and chroma before the Y/C clamp.

  * DECODER_SETUP - Setup (auto, off, on): See S-Video Input

  * The decoder standard is selected automatically as described under S-Video Input.

  * PAL_DECODER_MODE - PAL Decoder Mode (simple, delay-line, adaptive): Selects the PAL line decoding method; adaptive is usually the most robust, while simple can better resemble low-cost sets

  * BW_MODE - Monitor mode (off, BW, Y, C, Y+C): Practically the same as the S-Video setting, but represents feeding off the encoder hardware directly

  * COLOR_FILTER_MODE - Filter mode (notch, simple comb, adaptive comb): Selects composite luma/chroma separation.

  * NOTCH_WIDTH - Luma notch filter full width (MHz): Increasing this value reduces color bleeding at the expense of sharpness

  * NOTCH_ATTEN_DB - Luma notch prototype attenuation at half-width (dB); zero bypasses the notch

  * BANDPASS_WIDTH - Chroma bandpass full width (MHz): Increasing this value improves color resolution at the expense of introducing artifacts

  * BANDPASS_ATTEN_DB - Chroma bandpass prototype attenuation at half-width (dB); zero bypasses the bandpass

  * DISPLAY_BANDPASS_WIDTH - Display chroma bandpass width (MHz): Controls the display decoder bandpass; its design attenuation is fixed at 3 dB

  * COMB_FILTER_LUMA_ADAPT - Comb filter luma correlation factor: Affects the threshold for determining whether to engage the comb filter on luma when the adaptive comb filter is used; higher values require a stronger correlation between lines

  * COMB_FILTER_2D - Comb filter type (1D, 2D): When 2D is used, the comb filter will analyze the output result against the input for luma restoration; recommended to leave this on 2D

  * DISPLAY_BANDWIDTH_Y - Display bandwidth Y (MHz): See S-Video Input

  * DISPLAY_BANDWIDTH_C - Display bandwidth C (MHz): See S-Video Input

  * DISPLAY_CUTOFF_ATTEN_Y - Display cutoff attenuation Y (dB): See S-Video Input

  * DISPLAY_CUTOFF_ATTEN_C - Display cutoff attenuation C (dB): See S-Video Input

### RGB

These controls affect the translation of color to the electron guns.

The RGB input clamp subtracts a separate DC estimate from each RGB and sync
channel before limiting. It averages horizontal-porch samples from the current
and previous lines of the current field.
The SD clamp uses a 32 MHz working rate; the VGA clamp uses the timing
profile's pixel clock.
Each horizontal point averages up to 16 adjacent samples by default within its
sync-safe window; narrower windows use each available sample once.
The horizontal range is bounded by the framed source's left edge, the profile's
clamp porch limit, and 6 microseconds. Guard bands separate the sampled region
from H-sync and the border or active picture: 0.1 microseconds on each side in
SD, or 8 pixel clocks on each side in VGA. During vertical sync, horizontal
samples use the DC interval where H-sync normally occurs, with the same guard
bands at its edges. Upstream filtering can also spread border color into porch samples.
The Mega Drive profile's clamp porch limit uses the conservative 240-clock
back porch shared by its 192-line and H320 modes. If a sync-safe window
contains no samples after applying the guards, the clamp signals invalid geometry in magenta.

Previous-field geometry is reconstructed using the current timing settings;
the first field after a timing or source-size change may therefore be misaligned.

  * CLAMP_RGB_BYPASS - With `OPTION_DEBUG`, bypass RGB and sync clamping in both SD and VGA pipelines. Defaults off; undersized textures and packed padding retain their normal handling.

  * CLAMP_RGB_HORIZONTAL_SAMPLES - With `OPTION_DEBUG`, set the maximum adjacent samples per horizontal estimate in the SD and VGA RGB clamps from 1 to 32. Defaults to 16; narrow windows use fewer.

  * DISPLAY_BIAS_R, DISPLAY_BIAS_G, DISPLAY_BIAS_B - Bias R/G/B (IRE): Adjust gun black level for each channel

  * DISPLAY_GAIN_R, DISPLAY_GAIN_G, DISPLAY_GAIN_B - Drive R/G/B (dB): Adjust gun gain for each channel

  * DISPLAY_BANDLIMIT_R, DISPLAY_BANDLIMIT_G, DISPLAY_BANDLIMIT_B - Bandwidth R/G/B (MHz): Adjust high-frequency response of the R/G/B channels

  * DISPLAY_CUTOFF_ATTEN_R, DISPLAY_CUTOFF_ATTEN_G, DISPLAY_CUTOFF_ATTEN_B - Cutoff attenuation R/G/B (dB): Adjust filter roll-off strength for the R/G/B channels

## Factory Settings

These settings represent design parameters that are fixed to the display and cannot be changed after manufacturing.

### Geometry

  * ASPECT - Display aspect ratio (4:3, 16:9, 5:4, 16:10): Selects the aspect ratio of the simulated display. Content is adjusted to fit within the frame without distortion; this setting does not affect the content presentation aspect ratio

  * DEFLECTION_ANGLE - Deflection angle (°): Represents the CRT deflection geometry. Higher angles generally imply a shallower tube and stronger geometric demands on the raster

  * SCREEN_ANGLE_H - Screen angle H (°): The horizontal screen angle of curvature, typically a low angle of no more than 45°

  * SCREEN_ANGLE_V - Screen angle V (°): The vertical screen angle of curvature; use 0 for Trinitron displays

### Shadow Mask

  * TVL - Horizontal phosphor triad count: Effective horizontal phosphor density of the display

  * MASK_TYPE - Mask type (aperture, slot, shadow): Selects the mask layout; aperture is brightest, slot has medium brightness, shadow is darkest

  * MASK_INTENSITY - Mask intensity (%): Adjusts the strength of the mask effect; recommended to leave at 100 unless brightness is limited

### Colorimetry

  * COLORIMETRY_PRESET - Colorimetry preset (auto, custom, SMPTE, Japan, EBU, 709): Auto selects colorimetry from the active region; other choices override it

  * R_X, R_Y - Phosphor red x/y: Selects the chromaticity coordinate for the red primary when a preset is not used

  * G_X, G_Y - Phosphor green x/y: Selects the chromaticity coordinate for the green primary when a preset is not used

  * B_X, B_Y - Phosphor blue x/y: Selects the chromaticity coordinate for the blue primary when a preset is not used

  * W_X, W_Y - White point x/y: Selects the white point chromaticity coordinate

### Phosphors

  * PHOSPHOR_MANTISSA_R, PHOSPHOR_MANTISSA_G, PHOSPHOR_MANTISSA_B - Phosphor decay mantissa R/G/B (s): Selects the phosphor decay mantissa where decay time is mantissa * 10 ^ exponent seconds

  * PHOSPHOR_EXPONENT_R, PHOSPHOR_EXPONENT_G, PHOSPHOR_EXPONENT_B - Phosphor decay exponent R/G/B (base-10): Selects the phosphor decay exponent where decay time is mantissa * 10 ^ exponent seconds

  * PHOSPHOR_HOLD_R, PHOSPHOR_HOLD_G, PHOSPHOR_HOLD_B - Phosphor tail hold R/G/B (order): Adjusts tail strength of the phosphor decay. Higher values result in a longer overall decay

### Limiter

  * NTSC_CONVERSION - NTSC conversion matrix (off, on): Enables a conversion matrix for 525-line systems to approximate 1953 NTSC colors with limited phosphors; approximates non-standard color decoding on consumer-grade televisions

  * NTSC_CONVERSION_WEIGHT - NTSC conversion weight: The level of approximation the display should attempt to correct for when using the NTSC conversion matrix

  * LIMITER_TYPE - Limiter type (soft, hard): Chooses a soft or hard knee for signals that go beyond the compression point, after input gains and biases but before user controls

  * LIMITER_COMPRESSION_POINT - Compression point (IRE): The IRE level at which the compression knee will begin to be applied. When the hard knee is enabled, this becomes the maximum allowed output level

  * LIMITER_MAX_OUTPUT - Maximum output (IRE): The absolute IRE level that is allowed when the soft knee is used. Higher levels will be clipped

### RF Input

The AGC shader is experimental and retained for reference; release preset
pipelines do not use it.

RF paths apply composite AGC after demodulation, before composite separation.
It averages guarded sync and porch samples from the current and previous lines
of the current field, as for the clamp. It scales composite voltage so
sync minus porch is -0.4 without decoder setup or -0.475 with setup. During
vertical sync, the sync and porch sample intervals swap to follow the inverted
sync pulse. An invalid sampling window or non-negative or near-zero measured
sync amplitude produces an error signal.
Non-finite or unrepresentable AGC results also produce an error signal.

  * AGC_BYPASS - With `OPTION_DEBUG`, bypass RF AGC.

  * AGC_HORIZONTAL_SAMPLES - With `OPTION_DEBUG`, set the maximum adjacent samples per horizontal estimate from 1 to 32. Defaults to 16; narrow windows use fewer.

  * IQ_DEMOD_Q_WEIGHT - Vestigial weight: Has a minor effect on restoring luminance after RF demodulation

## System Settings

These settings apply to the system, i.e. everything that happens before the signal gets to the simulated display.

### DAC Noise

  * DAC_NOISE_AWGN_DB - DAC noise level (dB): Controls 1D blue-noise-like
    noise on RGB and sync. The parameter retains its historical name for
    compatibility with existing presets.

### Transmission Noise

  * TXRX_NOISE_AWGN_DB - Independent Gaussian noise level per channel (dB),
    including sync; defaults to -62 dB.
  * RF_TXRX_NOISE_AWGN_DB - Independent Gaussian noise level per IQ component
    (dB); defaults to -50 dB.

### RF Modulator

New DSP RF pipelines use the following shared TX/RX channel settings:

  * IQ_TX_FILTER_MODE - Transmitter filter: Selects consumer (0, default),
    broadcast (1) or legacy (2) shaping. Consumer is a causal Chebyshev-II
    asymmetric bandpass whose ringing trails edges. Its output is advanced to
    the color-phase-correct position nearest the low-frequency luma delay;
    residual raster displacement can be up to half a color-subcarrier cycle.
    Missing frame-start history and frame-end lookahead are treated as zero.
    Its tracking shelf is an upper-sideband approximation. Broadcast is the
    complementary VSB response. Legacy is the centered (non-causal) Hamming
    consumer bandpass. Other values produce magenta.

  * IQ_RF_TRACKING - Tracking (%): Adjusts consumer and legacy transmitter preemphasis from an unboosted bandpass (0%) through the standard compensation (50%, default) to extra boost (100%); ignored by broadcast and RX

The RF channel is fixed by the active timing and region: 525-line timing and
625-line N use System M/N; B and G share one channel; H, I, and D/K each have
their own. Each channel defines its upper and vestigial half-gain edges and
roll-offs (see `doc/filter_taps.md`); all filters are generated at build time.

  In automatic mode, 525-line regions use 4.2 MHz bandwidth and 0.55 MHz
  roll-off. 625-line PAL-B/G/H use 5.0 MHz and 1.066 MHz, PAL-I uses 5.5 MHz
  and 1.25 MHz, PAL-N uses 4.2 MHz and 0.55 MHz, and PAL-D/K uses 6.0 MHz
  and 0.57 MHz.

The following settings apply to the legacy RF pipeline:

  * USB_BANDWIDTH - Video channel bandwidth (MHz): The upper sideband bandwidth of the RF signal

  * LSB_BANDWIDTH - Vestigial bandwidth (MHz): The lower sideband bandwidth of the RF signal

  * USB_ROLL_OFF - Video channel roll-off (MHz): How much transition is allowed between the passband and stop band for the upper sideband RF signal

  * LSB_ROLL_OFF - Vestigial roll-off (MHz): How much transition is allowed between the passband and stop band for the lower sideband RF signal; usually 0.75 MHz

  * NOISE_MODE - Noise mode (fast, advanced): Fast is AWGN only; advanced has more realistic effects at the expense of performance

  * NOISE_AWGN_DB - AWGN level (dB): Determines the overall noise level of the RF signal

  * NOISE_PHASE_JITTER_DEG - Phase jitter (° RMS): The amount of phase jitter introduced to the RF signal

  * NOISE_GHOST1_DB - Ghost1 level (dB): Controls visibility of multipath ghost; for direct connections, a ghost is unlikely

  * NOISE_GHOST1_PIX - Ghost1 delay (px): Controls the offset of the multipath ghost

  * NOISE_IMPULSE_RATE - Impulse rate (ppm): The frequency of shot noise

  * NOISE_IMPULSE_DB - Impulse level (dB): The level for each shot-noise impulse

### Timing

  * TIMING_PROFILE - Timing reference: Selects the build-generated system timing profile. Profile 0 means not implemented; profiles 1–6 are SFC, PSX, canonical SD, Mega Drive, Neo Geo, and PC Engine. Neo Geo selects AES PAL timing at or below 55 Hz, then MVS at or below 59.392545 Hz and AES above it; a rounded 60 Hz report selects AES. Region selectors remap supported profiles to PAL-M or PAL-N where selected. See [the timing profile reference](https://www.scanlineclassic.com/theory/timings.html).

  Famicom pipelines can use profile 1 as an SFC-based timing estimate; it is
  not a separately measured Famicom timing profile.

  * TIMING_MODE - Timing mode (0 auto, 1–8 explicit): An explicit value selects the one-based mode order in the profile data, bypassing automatic size, refresh and region remapping. Profile 0 supports only auto. A value beyond the selected profile's mode count is invalid.

  A source with no subcarrier uses luma-only composite and S-Video processing;
  RGB, direct component, and RF transport remain independent of color lock.

  Timing clocks and field durations come from the selected profile. Field phase
  restarts if the 32-bit field counter wraps.

  * FIELD_ODD - Reverse standard field order (off, on): NTSC starts with the even field and PAL starts with the odd field; enabling this reverses the order

  Interlacing is inferred when the original image is taller than the total number of lines per field; vertically scaled inputs may therefore be misclassified.

  * PHASE_ZERO - Initial phase offset in degrees.

### RGB

These settings are identical in purpose to Display RGB, but apply at the system level earlier in the shader pipeline.

  * SYS_BIAS_R, SYS_BIAS_G, SYS_BIAS_B - Offset R/G/B (IRE): Sets black level for the system RGB channels before display simulation

  * SYS_GAIN_R, SYS_GAIN_G, SYS_GAIN_B - Gain R/G/B (dB): Sets gain for the system RGB channels before display simulation

  * SYS_BANDWIDTH_R, SYS_BANDWIDTH_G, SYS_BANDWIDTH_B - Bandwidth R/G/B (MHz): Controls frequency response of the system RGB channels

  * SYS_CUTOFF_ATTEN_R, SYS_CUTOFF_ATTEN_G, SYS_CUTOFF_ATTEN_B - Cutoff attenuation R/G/B (dB): Controls filter roll-off strength for the system RGB channels

### Component Video

  * SYS_BIAS_Y, SYS_BIAS_U, SYS_BIAS_V - Offset Y/U/V (IRE): Sets the offset for the given component channel

  * SYS_GAIN_Y, SYS_GAIN_U, SYS_GAIN_V - Gain Y/U/V (dB): Sets the gain for the given component channel

  * SYS_BANDWIDTH_Y, SYS_BANDWIDTH_C - Bandwidth Y/C (MHz): Controls frequency response of the Y/C components; lowpass filters use a fixed 3 dB cutoff attenuation

  * SYS_YC_TRAP_WIDTH - Y/C trap prototype width (MHz): Zero matches the bandpass prototype width; positive widths below 0.3 MHz use 0.3 MHz. Matching SYS_BANDWIDTH_C makes the trap and bandpass prototypes match

### Encoder

  * ENCODER_SETUP - Setup (match display, off, on): Pushes the luminance level by 7.5 IRE and normalizes gain before encoding; “match display” derives the setting from the active display standard

  * PAL phase alternation is selected automatically; `DEBUG_PAL` forces it on in debug mode.

### Famicom/NES Filter

  * FILTER_BANDWIDTH - Filter bandwidth (MHz): Controls the nominal low-pass bandwidth used by the Famicom/NES composite filter path

  * FILTER_CUTOFF_ATTEN - Filter cutoff attenuation (dB): Controls attenuation strength at the filter cutoff point in the Famicom/NES filter path

  * FILTER_DPD_AMOUNT_NS - Filter DPD amount (ns): Controls differential phase delay amount used to model brightness-dependent hue shift behavior

  * FILTER_DPD_CURVE - Filter DPD curve: Controls how strongly differential phase delay is concentrated into brighter signal regions

  * FILTER_DPD_IN_MIN - Filter DPD input min: Sets the lower input bound of the signal window mapped into DPD drive

  * FILTER_DPD_IN_MAX - Filter DPD input max: Sets the upper input bound of the signal window mapped into DPD drive

### Y/C Processing

  * SYS_BIAS_Y, SYS_BIAS_U, SYS_BIAS_V - Offset Y/U/V (IRE): Sets offset for the luminance and chroma channels in the Y/C path

  * SYS_GAIN_Y, SYS_GAIN_U, SYS_GAIN_V - Gain Y/U/V (dB): Sets gain for the luminance and chroma channels in the Y/C path

  * LUMA_LOWPASS_CUTOFF - Y lowpass cutoff (MHz): Controls luma lowpass frequency response

  * LUMA_LOWPASS_ATTEN - Y lowpass attenuation (dB): Controls the amount of attenuation at the lowpass cutoff

  * LUMA_NOTCH_ENABLE - Y notch filter (off, on): Enables a system-level notch filter to reduce color bleeding at the expense of sharpness

  * LUMA_NOTCH_WIDTH - Y notch filter width (MHz): Controls notch filter width

  * LUMA_NOTCH_ATTEN_DB - Y notch filter attenuation (dB): Controls notch filter attenuation

  * CHROMA_BANDPASS_WIDTH - Chroma bandpass width (MHz): Controls chroma separation frequency response; unlike the notch, this is strictly necessary for correct encoding

  * CHROMA_EDGE_ATTEN_DB - Chroma edge attenuation (dB): Controls how strongly the chroma bandpass tapers near its edge; increasing it can suppress artifacts at the expense of color detail

### Digital Video

  * WORKING_BITS - Working bit depth: Sets internal digital precision before later analog-style stages are applied; higher values reduce quantization error

  * YCBCR_MODEL - System color space (601, 709): Selects the digital YCbCr conversion matrix for the source path

  * DIGITAL_Y_FILTER_DECIMATION - Y bandwidth decimation: Reduces luminance bandwidth in the digital domain; lower effective bandwidth simulates softer filtering

  * DIGITAL_Cb_FILTER_DECIMATION - Cb bandwidth decimation: Reduces Cb chroma bandwidth in the digital domain

  * DIGITAL_Cr_FILTER_DECIMATION - Cr bandwidth decimation: Reduces Cr chroma bandwidth in the digital domain

  * DAC_BITS - Output bit depth: Sets the precision of the simulated digital-to-analog converter; lower values make quantization artifacts easier to see

  * DITHER - Dithering (off, on): Applies dithering before the DAC stage to reduce visible banding and quantization steps

  * VIDEO_MODE - Output mode (Composite, S-Video, Component): Selects which analog output path the digital encoder feeds

  * SYS_BIAS_Y, SYS_BIAS_U, SYS_BIAS_V - Offset Y/C/Pb/Pr (IRE): Sets output offsets for the simulated DAC path; exact channel meaning depends on VIDEO_MODE

  * SYS_GAIN_Y, SYS_GAIN_U, SYS_GAIN_V - Gain Y/C/Pb/Pr (dB): Sets output gain for the simulated DAC path; exact channel meaning depends on VIDEO_MODE

### Chroma Subsampling

  * CHROMA_SUBSAMPLE - Subsampling mode (auto, 4:4:4, 4:2:2, 4:2:0): Selects digital chroma subsampling format before later processing; lower chroma resolution can better match consumer digital video paths

### Digital Upsampler

  * UPSAMPLER_INPUT - Upsampler input type (RGB, YCbCr): Selects the signal domain fed into the digital upsampler

  * GAMMA_CORRECT_BLENDING - RGB: gamma correct blending (off, fast, accurate): Controls whether RGB upsampling blends in gamma-corrected space; accurate is best quality, fast is cheaper

## Global Options

These are compile-time options from `config/options.skel.cfg`. Unlike runtime parameters above, they are enabled by editing `config/options.cfg`.

  * OPTION_DEBUG - Enable debug parameters in shaders

  * OPTION_NOBEZEL - Disable bezel and glow rendering

  * OPTION_NOGLOW - Disable glow rendering when bezel rendering is enabled

  * OPTION_NOBEZEL_ZOOM - Apply additional zoom when bezel is disabled to compensate for bezel crop; default is 1.07 (7%)

  * OPTION_NOCOLOR - Disable color correction and treat the pipeline effectively as Rec.709

  * OPTION_NOCAT - Disable chromatic adaptation (for example, NTSC-J presets will render at 9300K relative to D65)

  * OPTION_DEFAULT_REGION_525, OPTION_DEFAULT_REGION_625 - Set the initial 525-line and 625-line region selector values; unset values default to 0

  * OPTION_FLAT - Force flat geometry with no curvature or geometric distortion

  * OPTION_NOSCANLINES - Disable blank scanline rendering

  * OPTION_NOMASK - Disable mask effects

  * OPTION_NOPHOSPHOR - Disable phosphor decay effects

  * OPTION_CRISPY - Disable R/G/B/Y bandwidth filters for the sharpest pixel response (does not disable chroma filters or special filters such as the Famicom filter; also disables sharpening)