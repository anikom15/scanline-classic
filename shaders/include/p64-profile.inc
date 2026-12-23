#include "p64-real.inc"
#include "p64-profile-data.inc"

#ifndef P64_PROFILE_INC
#define P64_PROFILE_INC

// Validity tag used for generated and legacy profile carrier-tick records.
const uint P64_PROFILE_VALID = 1u;
// Invalidity tag used when a profile mode does not exist.
const uint P64_PROFILE_INVALID = 0u;

// Pixel ratio represents an exact carrier-relative numerator/denominator pair.
const uint P64_RATIO_RELATIVE = 0u;
// Pixel ratio represents a fixed clock as numerator zero and its clock denominator.
const uint P64_RATIO_FIXED = 1u;
// Pixel ratio preserves the original (-1, 1) legacy sentinel in a separate tag.
const uint P64_RATIO_LEGACY = 2u;
// Pixel ratio is invalid for an unrecognized profile mode.
const uint P64_RATIO_INVALID = 3u;

// Profile carrier tick count with an explicit validity tag.
//
// Fields:
//   - `valid`: `P64_PROFILE_VALID` when the lookup succeeded
//   - `value`: exact low-first carrier-tick limbs, or zero when invalid
struct P64ProfileCarrierTicks {
    uint valid;
    uvec2 value;
};

// Tagged ratio with two-limb numerator and denominator values.
//
// Fields:
//   - `tag`: relative, fixed-clock, legacy, or invalid ratio kind
//   - `numerator`: low-first numerator limbs; zero for fixed-clock ratios
//   - `denominator`: low-first denominator limbs; fixed-clock divisor when fixed
struct P64ProfilePixelRatio {
    uint tag;
    uvec2 numerator;
    uvec2 denominator;
};

// Looks up a profile's integer carrier tick count.
//
// Parameters:
//   - `mode`: generated timing mode; zero selects the legacy profile
//
// Returns: valid tag and low-first tick limbs, or invalid tag and zero limbs
P64ProfileCarrierTicks p64_profile_carrier_ticks(int mode)
{
    uvec2 value;
    bool valid = timing_profile_subcarrier_ticks_parts(mode, value);
    return P64ProfileCarrierTicks(
        valid ? P64_PROFILE_VALID : P64_PROFILE_INVALID,
        valid ? value : uvec2(0u)
    );
}

// Looks up a tagged fixed, relative, legacy or invalid pixel-ratio record.
//
// Parameters:
//   - `mode`: generated timing mode; zero selects the legacy sentinel
//
// Returns: the ratio tag and two-limb numerator and denominator
P64ProfilePixelRatio p64_profile_pixel_ratio(int mode)
{
    uvec4 components = timing_profile_pixel_ratio_components(mode);
    return P64ProfilePixelRatio(
        components.x,
        uvec2(components.y, 0u),
        uvec2(components.z, 0u)
    );
}

// Looks up the exact binary64 pixel clock without using shader binary64.
//
// Parameters:
//   - `mode`: generated timing mode; zero selects the legacy clock
//
// Returns: the exact clock bits as `P64Real`; invalid modes return quiet NaN
P64Real p64_profile_pixel_clock_exact_hz(int mode)
{
    uvec2 bits = timing_profile_pixel_clock_exact_bits(mode);
    return P64Real(bits.x, bits.y);
}

// Looks up the exact nominal line width.
//
// Parameters:
//   - `mode`: generated timing mode; zero selects the legacy profile
//
// Returns: nominal width as `P64Real`; invalid modes return quiet NaN
P64Real p64_profile_nominal_width(int mode)
{
    uvec2 bits = timing_profile_nominal_width_bits(mode);
    return P64Real(bits.x, bits.y);
}

// Looks up the selected field's exact binary64 clock count.
//
// Parameters:
//   - `mode`: generated timing mode; zero is handled by the field-rate method
//   - `height`: source height used to select progressive or interlaced timing
//   - `frame_count`: frame index used for field parity
//   - `field_odd`: field-selection value; values greater than one half toggle parity
//
// Returns: the rounded field-clock count; invalid modes return quiet NaN
P64Real p64_profile_field_clock(int mode, float height, uint frame_count, float field_odd)
{
    uvec2 numerator;
    uvec2 denominator;
    if (!timing_profile_field_clock_bits(
            mode, height, frame_count, field_odd, numerator, denominator))
        return P64Real(0u, 0x7ff80000u);
    return p64_real_div(
        P64Real(numerator.x, numerator.y),
        P64Real(denominator.x, denominator.y)
    );
}

// Computes the selected field rate multiplied by the requested subframe count.
//
// Parameters:
//   - `mode`: generated timing mode; zero selects the binary32 legacy rate
//   - `height`: source height used to select progressive or interlaced timing
//   - `frame_count`: frame index used for field parity
//   - `field_odd`: field-selection value; values greater than one half toggle parity
//   - `total_subframes`: positive number of shader subframes
//   - `legacy_field_rate`: positive finite field rate used only for mode zero
//
// Returns: the rounded field rate; invalid modes, rates or subframe counts return NaN
float p64_subframe_field_rate(
    int mode, float height, uint frame_count, float field_odd,
    uint total_subframes, float legacy_field_rate)
{
    P64Real invalid = P64Real(0u, 0x7ff80000u);
    if (total_subframes == 0u)
        return p64_real_to_f32(invalid);
    if (mode == 0) {
        if (!(legacy_field_rate > 0.0) || isinf(legacy_field_rate))
            return p64_real_to_f32(invalid);
        return legacy_field_rate * float(total_subframes);
    }
    if (mode < 0)
        return p64_real_to_f32(invalid);

    if (total_subframes <= 16u) {
        uvec2 numerator;
        uvec2 denominator;
        if (timing_profile_field_clock_bits(
                mode, height, frame_count, field_odd, numerator, denominator)
            && denominator == uvec2(0u, 0x3ff00000u)) {
            float field_clock_value = p64_real_to_f32(P64Real(numerator.x, numerator.y));
            if (field_clock_value > 0.0 && field_clock_value < 16777216.0
                && floor(field_clock_value) == field_clock_value) {
                uint rate_bits = timing_profile_subframe_field_rate_bits(
                    mode, uint(field_clock_value), total_subframes);
                if ((rate_bits & 0x7f800000u) != 0x7f800000u)
                    return uintBitsToFloat(rate_bits);
            }
        }
    }

    P64Real field_clocks = p64_profile_field_clock(mode, height, frame_count, field_odd);
    P64Real pixel_clock = p64_profile_pixel_clock_exact_hz(mode);
    P64Real zero = P64Real(0u, 0u);
    if (!p64_real_gt(field_clocks, zero) || !p64_real_gt(pixel_clock, zero))
        return p64_real_to_f32(invalid);

    P64Real rate = p64_real_div(pixel_clock, field_clocks);
    rate = p64_real_mul(rate, p64_real_from_u32(total_subframes));
    return p64_real_to_f32(rate);
}

#endif
