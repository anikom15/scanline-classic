#ifndef P64_PROFILE_DATA_INC
#define P64_PROFILE_DATA_INC

// Returns fixed SD working width/rate and output width/rate, or NaNs for invalid modes.
vec4 timing_profile_sd_sample_geometry(int mode);

// Returns exact binary64 clock bits; invalid modes return quiet NaN bits.
uvec2 timing_profile_pixel_clock_exact_bits(int mode);

// Returns exact binary64 nominal line-width bits; invalid modes return NaN bits.
uvec2 timing_profile_nominal_width_bits(int mode);

// Selects exact field-clock numerator and denominator bits for a profile field.
bool timing_profile_field_clock_bits(
    int mode, float height, uint frame_count, float field_odd,
    out uvec2 numerator, out uvec2 denominator);

// Selects exact storage-length clock factors; false means invalid mode or height.
bool timing_profile_storage_factors_bits(
    int mode, float height, uint frame_count, float field_odd,
    out uvec2 clocks, out uvec2 scale);

// Writes carrier ticks as two low-first integer limbs; false means invalid mode.
bool timing_profile_subcarrier_ticks_parts(int mode, out uvec2 ticks);

// Encodes relative, fixed, legacy and invalid pixel-ratio records with tags 0-3.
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
