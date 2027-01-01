# Parameters Cheatsheet

Copyright (c)  2025-2026  W. M. Martinez.

Copying and distribution of this file, with or without modification,
are permitted in any medium without royalty provided the copyright
notice and this notice are preserved.  This file is offered as-is,
without any warranty.

A quick reference to common parameters across Scanline Classic presets and shaders. Values shown are typical ranges.

## Global Options

These are compile-time options from `config/options.skel.cfg`. Unlike runtime parameters, they are enabled by editing `config/options.cfg`. See `config/options.skel.cfg` for more information.

## User Settings

Represents controls accessible to an end user.

### Common Controls

  * USER_PICTURE - Picture (%): Display 'Picture' or 'Contrast' control
  * USER_BRIGHTNESS - Brightness (%): Display 'Brightness' or 'Black level' control

### Video Controls

  * USER_COLOR - Color (%): Controls saturation, can be calibrated with blue toggle
  * USER_TINT - Tint (°): Controls tint, can be calibrated with blue toggle; should be set to 0 for PAL
  * USER_SHARPNESS - Sharpness (%): Controls the mixing amount for a twin-peak sharpening circuit
  * USER_MONOCHROME - Monochrome mode (off, standard, sepia): For composite, S-Video, and component inputs, supresses chroma signal entirely. Use it to eliminate color bleed on black and white signals

### Professional Controls

  * USER_GAMMA - Gamma (0.1): Adjusts the relative gamma by 0.1 increments; the reference gamma is 2.4, so setting this to -2 will set the display gamma target to 2.2
  * USER_H_SIZE - Horizontal size (%): Adjusts electronic display width
  * USER_V_SIZE - Vertical size (%): Adjusts electronic display height
  * USER_H_POS - Horizontal position (%): Adjusts horizontal center
  * USER_V_POS - Vertical position (%): Adjusts vertical center
  * USER_BLUE_ONLY - Blue toggle (off, on): Sets the display to output only the blue channel for color calibration
  * USER_UNDERSCAN_TOGGLE - Underscan toggle (off, on): Shrinks the picture; use it to quickly check the overscan region

### Input Modes

  * BW_ENABLE - Monitor mode (off, on): Enables monitor mode, where the image is displayed in a single color with high resolution
  * BW_PHOSPHOR - Monitor phosphor (P4, P45, P1, P31, P3): Selects the phosphor to use for monitor mode; P4 and P45 are white, P1 and P31 are green, P3 is amber
  * BW_MODE - Monitor mode: Redirects channels to monitor input; the selection varies according to input type:
    * RGB - RGB, R, G, B, RG, RB, GB
    * YPbPr - YPbPr, Y, Pb, Pr, YPb, YPr, PbPr
    * YC - YC, Y, C
    * CV/RF - YC, Y, C (input passes through the prefilter to get separate Y and C)

## Output Settings

Controls the presentation of the simulated display on the output display.

### Viewport

  * VIEWPORT_H_POS - Viewport horizontal position: Adjusts horizontal center of the viewport relative to the final display
  * VIEWPORT_V_POS - Viewport vertical position: Adjusts vertical center of the viewport relative to the final display
  * ZOOM - Viewport zoom (%): Zooms or shrinks the display area
  * SCREEN_FOCUS - Focus (%): Controls the sharpness of the curvature filter

### Bezel

  * BEZEL_ZOOM - Bezel zoom: Scales the bezel artwork independently of the viewport; useful when matching a larger or smaller cabinet opening
  * BEZEL_GAIN - Bezel gain (dB): Adjusts brightness of the bezel
  * BEZEL_BIAS - Bezel bias (IRE): Adjusts black level of the bezel

### Glow

  * GLOW_WEIGHT - Glow weight: Adjusts the mixing amount of glow upon the bezel
  * GLOW_TEMPERATURE - Glow color temperature: Adjusts bias toward or away from blue; generally, white light appears bluer as it diffuses
  * GLOW_DIFFUSION - Glow diffusion (low, medium, high): Adjusts how diffuse the glow sampling will be; increasing it impacts performance
  * GLOW_RADIUS_PERCENT - Glow radius: Affects radius of sample steps for the glow
  * GLOW_COMPRESSION - Glow saturation: Lowering this value reduces the saturation of the glow, simulating how light becomes white as it mixes
  * GLOW_DITHER - Glow dither (dB): Adds dithering to large glow gradients to reduce banding; stronger dither can be helpful on low-bit-depth output paths
  * GLOW_FALLOFF - Glow falloff: Increasing this value causes the glow to darken more rapidly as it spreads away from the viewport
  * EDGE_GUARD_PERCENT - Glow edge margin: Reserves space near the viewport edge so the glow does not clip or sample too aggressively at the border

## Service Settings

Represents controls available either through the service menu, from the back of the unit, or otherwise practically possible for a technician to adjust.

### Geometry

  * UNDERSCAN - Underscan (%): The amount of extra space to display when the underscan mode is enabled
  * S_CORRECTION_H - Horizontal S-correction (%): Electronic polynomial geometry correction
  * S_CORRECTION_V - Vertical S-correction (%): Electronic polynomial geometry correction
  * TRAPEZOIDAL_CORRECTION - Trapezoidal correction (%): Can be used to correct for pincushion, relative to the electronic picture
  * CORNER_CORRECTION - Corner correction (%): Tucks in the corners without affecting other parts of the screen
  * MAGNETIC_CORRECTION - Magnetic correction (%): Used to correct for pincushion, relative to the physical screen

### Beam Spot
  
  * SCANLINE_BLANK_WEIGHT - Beam spot resolution (%): Controls how much blank scanlines are darkened. Simulates how different beam spot sizes and TVL can affect blank scanline visibility
  * BEAM_LIMIT_PERCENT - Beam brightness range (%): Limits how far brightness is made up for the light lost between scanlines. Make-up gain up to 2 is always applied in full. At 0 gain stops at 2, at 100 it is unlimited, and values between compress it toward a ceiling with a tanh curve
  * BEAM_FOCUS - Beam focus (%): Adjusts sharpness of the beam spot
  * BEAM_BLOOM - Beam bloom intensity (%): Adjusts how much beam spot deflection distortion occurs from bright signals; value represents the difference in width of 90 IRE window to a 10 IRE window

### RGB Amplifier

These controls affect the translation of color to the electron guns.

  * DISPLAY_CONVERSION - Consumer-preferred color conversion (off, on): Enables a conversion matrix that approximates emphasized colors of consumer displays, particularly flesh tones
  * CONVERSION_WEIGHT_60 - 525-line conversion weight: Drive level for the conversion matrix on 525-line content
  * CONVERSION_WEIGHT_50 - 625-line conversion weight: Drive level for the conversion matrix on 625-line content; in practice, less than the 525-line weight
  * DISPLAY_BIAS_R/G/B - Bias R/G/B (IRE): Adjust electron gun average level for each channel
  * DISPLAY_GAIN_R/G/B - Drive R/G/B (dB): Adjust electron gun amplitude for each channel

### RGB Filter

  * DISPLAY_CUTOFF - Cutoff frequency (MHz): Sets cutoff frequency of RGB filter, the point at which attenuation is perceptible
  * DISPLAY_STOPBAND - Stopband frequency (MHz): Sets the frequency at which a significant attenuation will be applied to the RGB input

### Video Decoder

These controls are available for video input types: RF, composite, and S-Video, and affect the decoding to RGB.

  * DECODER_SETUP - Setup (auto, off, on): Auto enables setup only when set to NTSC-M, or when NTSC-M is automatically detected; NTSC-J, PAL-M, and 625-line regions do not use setup. When enabled, the decoder compensates for setup's reduced signal amplitude. Note that the display's clamp removes any DC offset, so this does not affect how the pedestal is removed. Any DC offset is removed as long as the clamp is enabled regardless of this setting.
  * PAL_DECODER_MODE - PAL Decoder Mode (simple, delay-line, adaptive): Selects the PAL line decoding method. This only activates when the display is set to a PAL region either manually or through auto-detection.
  * DISPLAY_CUTOFF_Y/BR - Display cutoff frequency Y / B-Y/R-Y (MHz): Specifies the frequency response limit of the luma and chroma channels
  * DISPLAY_STOPBAND_Y/BR - Stopband frequency Y / B-Y/R-Y (MHz): Specifies the frequency where strong attenuation of the luma and chroma channels begins

#### Composite Video Decoder

These controls are available only for RF and composite inputs.

  * COLOR_FILTER_MODE - Filter mode (notch, simple comb, adaptive comb): Selects composite luma/chroma separation. Notch is the most reliable for 240p content. Comb produces its best results when the input signal is as close to a canonical, standards-compliant NTSC signal as much as possible. Adaptive comb attempts to select the best choice for each individual sample using a correlation method.
  * DISPLAY_BANDPASS_WIDTH - Chroma bandpass prototype width (MHz): Also specifies the prototype width of the notch filter so that the filters always match. Increasing this value improves color resolution and reduces color bleed at the expense of sharpness. These filters are only used by the notch and adaptive comb color filter modes.
  * COMB_FILTER_LUMA_ADAPT - Comb filter luma correlation factor: Affects the threshold for determining whether to engage the comb filter on luma when the adaptive comb filter is used; higher values require a stronger correlation between lines

### YC Amplifier

The amplifier applies after chroma demodulation and the YBR clamp, and after sharpening. It works on Y, B-Y and R-Y, and each component has its own drive and bias.

  * DISPLAY_BIAS_Y/BY/RY - Bias Y, B-Y and R-Y (IRE): Sets the DC bias applied to each component
  * DISPLAY_GAIN_Y/BY/RY - Drive Y, B-Y and R-Y (dB): Sets the amplifier gain applied to each component

Rename note: the former Bias C and Drive C controls are replaced by Bias B-Y, Bias R-Y, Drive B-Y and Drive R-Y. Values saved under DISPLAY_BIAS_C and DISPLAY_GAIN_C are not migrated and no longer apply; set the new controls.

## Factory Settings

These settings represent design parameters that are fixed to the display and cannot be changed after manufacturing.

### Region Selection

Region selection overrides for the display side. Auto mode matches the region to the current system timing.

  * REGION_SELECT_525 - 525-line display region (auto, J, NTSC-M, 3 PAL-M): Selects the regional standard for 525-line sources
  * REGION_SELECT_625 - 625-line display region (auto, G, I, B, H, N, D/K): Selects the 625-line display and RF standard; PAL-N has a distinct display chroma carrier; All 625-line modes use PAL color demodulation, never NTSC and SECAM

  If PAL-M or PAL-N system timing is unavailable, the system uses NTSC-M or PAL-G timing respectively. Composite and S-Video displays follow the source carrier when it is within 1 kHz of the selected region's nominal frequency; otherwise they output monochrome. This approximates color-burst lock.

### Raster

Settings related to how the display arranges lines vertically across a field

  * DOUBLE_REFRESH - Double refresh rate (off, 625-line only, all systems): Selects whether to reduce interlace flicker. 625-line only applies to sources at or below 55 Hz; All systems applies to all sources. Uses subframes when available. This represents a real feature of late model consumer CRTs, primarily for 50 Hz regions where the flicker was more noticeable.

### Geometry

Settings related to the physical construction of the display

  * ASPECT - Display aspect ratio (4:3, 16:9, 5:4, 16:10): Selects the aspect ratio of the simulated display. The picture is laid out for a 4:3 tube and stretches with the selected shape: at 16:9, anamorphic content appears correct and 4:3 content appears wide
  * DEFLECTION_ANGLE - Deflection angle (°): Represents the CRT deflection geometry. Higher angles generally imply a shallower tube and stronger geometric demands on the raster
  * SCREEN_ANGLE_H - Screen angle H (°): The horizontal screen angle of curvature, typically a low angle of no more than 45°
  * SCREEN_ANGLE_V - Screen angle V (°): The vertical screen angle of curvature; use 0 for Trinitron displays

### Shadow Mask

Settings related to the mask used to distinguish the color triads on the display

  * TVL - Horizontal phosphor triad count: Effective horizontal phosphor density of the display
  * MASK_TYPE - Mask type (aperture, slot, shadow): Selects the mask layout; aperture has the highest resolution, shadow has the lowest
  * MASK_INTENSITY - Mask intensity (%): Adjusts the strength of the mask effect; recommended to leave at 100, but can be lowered to reduce moiré.

### Colorimetry

Defines the colors of the phosphor used for the display. These settings only apply when monitor mode is disabled. For altering the color in monitor mode, see BW_MODE.

  * COLORIMETRY_PRESET - Colorimetry preset (auto, custom, SMPTE, Japan, EBU, 709): Auto selects colorimetry from the active region; other choices override it
  * COLORIMETRY_R_X/Y - Phosphor red x/y: Selects the chromaticity coordinate for the red primary when a preset is not used
  * COLORIMETRY_G_X/Y - Phosphor green x/y: Selects the chromaticity coordinate for the green primary when a preset is not used
  * COLORIMETRY_B_X/Y - Phosphor blue x/y: Selects the chromaticity coordinate for the blue primary when a preset is not used
  * COLORIMETRY_W_X/Y - White point x/y: Selects the white point chromaticity coordinate

### Phosphors

Affects the persistence of phosphors when monitor mode is disabled.

  * PHOSPHOR_DECAY_10_R/G/B - Phosphor 10% decay R/G/B (ms): The time it takes for a phosphor to decay to 10% of its excitation level, in milliseconds
  * PHOSPHOR_DECAY_0P1_R/G/B - Phosphor 0.1% decay R/G/B (s): The time it takes for a phosphor to decay to 0.1% of its excitation level, in seconds

### Limiters

There are two independent limiters: YC and RGB. Each limiter operates off of its own settings. The YC limiter applies to the composite signal before demodulation, ahead of the YBR clamp, sharpening and amplification. Negative luma is limited to half the positive limits: the hard knee clips at minus half the compression point, and the soft knee levels off at minus half the maximum output. Chroma stays symmetric. The RGB limiter applies after filtering and amplification, and is the last stage before the RGB signal is converted into linear light signals.

  * LIMITER_RGB/YC_TYPE - Limiter type (soft, hard): Chooses a soft or hard knee for signals that go beyond the compression point
  * LIMITER_R/G/B/Y/C_COMPRESSION_POINT - Compression point (IRE): The IRE level at which the compression knee will begin to be applied. When the hard knee is enabled, this becomes the maximum allowed output level
  * LIMITER_R/G/B/Y/C_MAX_OUTPUT - Maximum output (IRE): The absolute IRE level that is allowed when the soft knee is used. Higher levels will be clipped

## System Settings

These settings apply to the system, i.e. everything that happens before the signal gets to the simulated display.

### RF Modulator

Settings for the system-side RF modulator. The receiver's configuration is fixed.

  * IQ_TX_FILTER_MODE - Transmitter filter (consumer, broadcast, legacy): Selects the filter design for the modulation VSB filter. Consumer is a Chebyshev type II bandpass filter that only approximates an actual VSB filter. Broadcast is an FIR approximation of an ideal VSB filter. Legacy is an FIR Hamming window sinc bandpass filter.
  * IQ_RF_TRACKING - Tracking (%): When consumer transmitter filter is selected, tracking preemphasizes the chroma subcarrier to reduce loss of color. 50% results in the closest match to original saturation. A lower value results in reduced saturation, while a higher value adds additional saturation.
  * RF_TXRX_NOISE_FEEDBACK_DB - Feedback (dB): Reflection amount from imperfect RF transmission. This creates noisy tails when strong dark-light transitions occur.
  * RF_TXRX_NOISE_XTALK_DB - Crosstalk (dB): Controls imbalance of the upper and lower sidebands of the RF signal. This creates noisy tails when strong dark-light transitions occur.
  * RF_TXRX_NOISE_AWGN_DB - AWGN (dB): Amount of white noise added to the RF signal. Increasing this degrades the picture indiscriminately.

### Baseband Transmission

Represents system degradation at transmission level, before RF

  * TXRX_NOISE_FEEDBACK_DB - Feedback (dB): Reflection amount from imperfect transmission. This causes bright tails to appear when strong transitions occur.
  * TXRX_NOISE_XTALK_DB - Crosstalk (dB): Controls crosstalk between channels, where a fast transition causes bleed into adjacent channels. For example in RGB, a fast red transition creates a tail on green, blue, and the sync channel. For S-Video, fast luma transitions create a tail on chroma, and fast chroma transitions create a tail on luma. Composite video is immune to this effect.
  * TXRX_NOISE_AWGN_DB - AWGN (dB): Amount of white noise added to the signal. Increasing this degrades the picture indescriminately.

### Amplifiers

The amplifier available depends on the input type.

  * SYS_BIAS(_Y/C/R/G/B) - Offset (Y/C/R/G/B) (IRE): DC offset for indicated channel
  * SYS_GAIN(_Y/C/R/G/B) - Gain (Y/C/R/G/B) (dB): Gain for indicated channel

### Video Encoder

These settings affect composite, RF, and S-Video inputs. There are different encoding architectures, and the settings that are available depend on the architecture of the simulated system.

  * ENCODER_SETUP - Setup (match display, off, on): Indicates to the encoder whether to include setup or not. Match display aligns with whatever the display's region select determines. For most systems, this should be set to off regardless.
  * CARRIER_SHAPE - Carrier shape (clean, distorted): Determines if the modulation carrier is a square wave or a sine wave.
  * SVIDEO - Output mode (composite, S-Video): Composite mode sums the luma and chroma into a single channel before going to the amplifier-transmission stage. S-Video mode keeps them separate.
  * SYS_YC_FILTER_TYPE - Filter type (Gaussian, Butterworth): Selects the filter type of the luma and chroma filters. Internally, the filters may be lowpass filters on luma (Y) and color difference channels (B-Y, R-Y), or may be a lowpass filter on Y and a bandpass filter on modulated chroma (C).
  * SYS_BANDWIDTH_Y - Bandwidth Y (MHz): Lowpass filter cutoff frequency for luma channel
  * SYS_BANDWIDTH_BR - Bandwidth B-Y/R-Y (MHz): Sets prototype lowpass filter cutoff frequency for the color difference channels. This is the effective bandwidth of the baseband color difference channels, regardless of whether the filter is implemented as a lowpass or bandpass filter.
  * SYS_YC_TRAP - Y/C trap filter (off, on): Enables or disables an additional luma notch filter that can match the chroma bandpass filter. When enabled, color artifacts are reduced at the expense of resolution.
  * SYS_YC_TRAP_WIDTH - Y/C trap prototype width (MHz): Sets the prototype lowpass filter cutoff frequency for the trap filter. Setting this to 0 matches the filter to the chroma filter.
  * SYS_YC_FILTER_TRACKING_E - Y/C bandpass tracking error (%): Discrete analog filters are not able to perfectly match the subcarrier frequency. This sets the relative distance of the filter's center frequency to the subcarrier frequency. Positive values are higher than the subcarrier frequency, and negative values are lower. Widening the bandpass filter can reduce the impact of the error.
  * SYS_YC_TRAP_E - Y/C trap tracking error (%): Sets an adjustment to the trap filter using the same relationship to the subcarrier as the bandpass tracking error.
  * YC_CARRIER_LEAKAGE - Carrier leakage (dB): Sets the level of residual chroma signal from the modulator. This represents the *measured* value from the modulator output, not the direct carrier amplitude of the individual color difference modulators. Increasing this value adds a DC offset to chroma, which is compensated by the display's clamping circuitry. The result is an overall loss of color.
  * YC_IQ_GAIN_IMBALANCE - IQ gain imbalance (dB): Sets the amplitude imbalance between B-Y and R-Y, shifting the tint and saturation of the signal. Note that NTSC and PAL displays cope with this imbalance differently.
  * YC_IQ_PHASE_IMBALANCE - IQ phase imbalance (°): Sets the phase imbalance between B-Y and R-Y, shifting the tint of the signal. Note that NTSC and PAL displays cope with this imbalance differently.
  * CV_DIFFERENTIAL_GAIN - Differential gain (%): Affects only composite signals; sets the maximum amplitude distortion on chroma from luma
  * CV_DIFFERENTIAL_PHASE - Differential phase (°): Affects only composite signals; sets the maximum phase distortion on chroma from luma. Negative values lag the chroma

### Summing Network

Resistive network applying a simple weighting to each input channel (up to four channels)

  * SUM_RW/GW/BW/AW - Channel 1/2/3/4 weight: Sets the weight for the indicated channel

### System Bandlimiter

Represents overall bandwidth limitations of the system. Cutoff may be the Nyquist rate of the pixel clock, or may be the Nyquist rate of the internal DSP implementation, whichever is less.

  * SYS_FILTER_TYPE - Filter type (Gaussian, Butterworth): Bandlimit filter type
  * SYS_FILTER_ATTEN - Filter attenuation (dB): Filter attenuation at cutoff
  * COMPENSATE_SINC_ROLLOF - Compensate sinc rolloff (off, on): A non-filtered DAC has a frequency response of sinc x. This compensates for that response with a simple gain function.

### Trace noise

Represents interactions between channel traces. In general, these interactions are more deterministic than transmission domain effects.

  * TRACE_NOISE_FEEDBACK_DB - Feedback (dB): Reflection amount of a channel on itself
  * TRACE_NOISE_XTALK_DB - Crosstalk (dB): Amount of interaction of a channel upon adjacent channels according to the supplied layout
  * TRACE_LAYOUT - Layout (RGB, RGBY, RGBX): The geometric definition of traces. Y is the luma of the RGB channels. X is the subcarrier.

### DAC Noise

  * DAC_NOISE_AWGN_DB - DAC noise level (dB): Controls 1D blue-shaped noise on DAC channels
  * DAC_NOISE_JITTER_UI - Jitter (% UI RMS): Controls timing jitter of pixel clock. Famicom composite and RF presets apply only the per-sample part, which is much weaker: a whole-line shift would rotate the hue.

### System Sync

The sync channel is used for noise modeling.

  * SYS_SYNC_TYPE - Sync type (CSync/RGBHV, TTL, RGsB): Selects the sync type: composite sync / separate horizontal-vertical sync, TTL sync (CSync with a hot sync signal), and sync-on-green.

### Timing

  * TIMING_PROFILE - Timing reference: Selects the build-generated system timing profile. Profile 0 is Arcade General, which derives its timing from the source size, aspect and frame rate; the `arcade/jamma-*` presets use it. Profiles 1–6 are SFC, PSX, canonical SD, Mega Drive, Neo Geo, and PC Engine. Region selectors remap supported profiles to PAL-M or PAL-N where selected. See [the timing profile reference](https://www.scanlineclassic.com/theory/timings.html).
  * TIMING_MODE - Timing mode (0 auto, 1–8 explicit): An explicit value selects the one-based mode order in the profile data, bypassing automatic size, refresh and region remapping. Profile 0 accepts only TIMING_MODE 0 to 3, where 1, 2 and 3 force the low, medium and high content class. A value beyond the selected profile's mode count is invalid.
  * ARCADE_MONITOR - Arcade monitor (0 SD, 1 medium, 2 high): Set by the `arcade/jamma-*` presets. The monitor sets the highest content class it can show; content above it shows the diagnostic color. Zero also rejects field heights above 300.
  * ARCADE_INTERLACE - Arcade interlace (0 never, 1 by source height): Set by the `arcade/jamma-*` presets. With 1, a source at or above the monitor's switch height (328, 432 or 656 lines) is shown as interlaced fields of half its height.
  * PHASE_ZERO - Initial phase offset (°): Phase of the first clock of the first field, from -180° to 180°; the default remains 0°. To express an old setting above 180°, subtract 360°.
  * FIELD_ODD - Reverse standard field order (off, on): NTSC starts with the even field and PAL starts with the odd field; enabling this reverses the order

## Special Settings

Specialized settings for individual systems

### PC Engine (PCE)

  * SPECIAL_PCE_INPUT_TYPE - Input type (RGB, composite): Some PCE emulators output an approximation of the PCE's native YC3 palette. Scanline Classic's PCE simulation implement the RGB-to-YC3 conversion itself using the native PCE lookup table. It is recommended to set the emulator's output to RGB and set this setting to RGB. If that's not possible, this setting can be set to composite so that the conversion is bypassed and the direct values from the emulator are used.
