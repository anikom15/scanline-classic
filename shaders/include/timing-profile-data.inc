#ifndef TIMING_PROFILE_DATA_INC
#define TIMING_PROFILE_DATA_INC

// Returns fixed SD working width/rate and output width/rate, or NaNs for invalid modes.
vec4 timing_profile_sd_sample_geometry(int mode);

// Returns exact binary64 clock bits; invalid modes return quiet NaN bits.
uvec2 timing_profile_pixel_clock_exact_bits(int mode);

// Selects exact storage-length clock factors; false means invalid mode or height.
bool timing_profile_storage_factors_bits(
    int mode, float height, uint frame_count, float field_odd,
    out uvec2 clocks, out uvec2 scale);

// Selects precomputed storage geometry for the generated profile field.
//
// Parameters:
//   - `mode`: generated timing mode
//   - `height`: source height selecting progressive or interlaced timing
//   - `frame_count`: frame index used for field parity
//   - `field_odd`: values greater than one half toggle parity
//
// Returns: field clocks, twice the nominal-line equivalent (zero unless integral),
//   and fixed 32/16 MHz lengths; invalid modes or heights return NaNs
vec4 timing_profile_storage_geometry(int mode, float height, uint frame_count, float field_odd);

// Writes carrier ticks as two low-first integer limbs; false means invalid mode.
bool timing_profile_subcarrier_ticks_parts(int mode, out uvec2 ticks);

// Relative ratio between pixel clock and carrier frequency.
const uint TIMING_PIXEL_RATIO_RELATIVE = 0u;
// Fixed pixel clock in Hz.
const uint TIMING_PIXEL_RATIO_FIXED = 1u;
// Legacy pixel-clock sentinel.
const uint TIMING_PIXEL_RATIO_LEGACY = 2u;
// Invalid profile identifier.
const uint TIMING_PIXEL_RATIO_INVALID = 3u;

// Looks up the pixel-clock ratio record for a timing profile.
//
// Parameters:
//   - `mode`: generated timing mode; zero selects the legacy sentinel
//
// Returns: ratio tag, numerator, denominator and a reserved zero word
uvec4 timing_profile_pixel_ratio_components(int mode);

// Looks up a precomputed field rate for catalog field clocks.
//
// Parameters:
//   - `mode`: generated timing mode; zero and invalid modes are not present
//   - `field_clocks`: positive integer field-clock count from the timing profile
//   - `subframes`: shader-subframe count in the inclusive range 1-16
//
// Returns: binary32 field-rate bits, or quiet NaN bits when no entry matches
uint timing_profile_subframe_field_rate_bits(int mode, uint field_clocks, uint subframes);

#endif
