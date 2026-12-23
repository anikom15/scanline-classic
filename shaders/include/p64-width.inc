#include "p64-real.inc"
#include "p64-profile.inc"

#ifndef P64_WIDTH_INC
#define P64_WIDTH_INC

// Semantic line-width value encoded as a binary64 bit pattern in two words.
//
// Fields:
//   - `lo`: low 32 bits of the binary64 encoding
//   - `hi`: high 32 bits of the binary64 encoding
struct P64Width {
    uint lo;
    uint hi;
};

// Converts a general software binary64 value to the width semantic type.
//
// Parameters:
//   - `value`: binary64 value to wrap
//
// Returns: the same encoded value as a `P64Width`
P64Width p64_width_from_real(P64Real value)
{
    return P64Width(value.lo, value.hi);
}

// Converts a width value to the general software binary64 type.
//
// Parameters:
//   - `width`: width value to unwrap
//
// Returns: the same encoded value as a `P64Real`
P64Real p64_width_to_real(P64Width width)
{
    return P64Real(width.lo, width.hi);
}

// Promotes a binary32 width exactly to the software binary64 representation.
//
// Parameters:
//   - `value`: binary32 width
//
// Returns: the exactly promoted width
P64Width p64_width_from_f32(float value)
{
    return p64_width_from_real(p64_real_from_f32(value));
}

// Converts a width to binary32 using round-to-nearest, ties-to-even.
//
// Parameters:
//   - `width`: width value to convert
//
// Returns: the correctly rounded binary32 value
float p64_width_to_f32(P64Width width)
{
    return p64_real_to_f32(p64_width_to_real(width));
}

// Tests whether a width compares greater than zero.
//
// Parameters:
//   - `width`: width value to test
//
// Returns: true for positive finite values and positive infinity; false for NaN
bool p64_width_positive(P64Width width)
{
    return p64_real_gt(p64_width_to_real(width), P64Real(0u, 0u));
}

// Tests whether a width is positive and finite.
//
// Parameters:
//   - `width`: width value to test
//
// Returns: true only for finite values greater than zero
bool p64_width_positive_finite(P64Width width)
{
    P64Real value = p64_width_to_real(width);
    return p64_width_positive(width) && p64_real_is_finite(value);
}

// Divides a width by two, using exact exponent adjustment on [1, 2^31].
// Other widths use the general P64 multiply path.
//
// Parameters:
//   - `width`: width to halve
//
// Returns: the correctly rounded half-width
P64Width p64_width_half(P64Width width)
{
    P64Real value = p64_width_to_real(width);
    P64Real minimum = P64Real(0u, 0x3ff00000u);
    P64Real maximum = P64Real(0u, 0x41e00000u);
    if (p64_real_ge(value, minimum) && p64_real_le(value, maximum))
        return P64Width(width.lo, width.hi - 0x00100000u);

    P64Real half_value = P64Real(0u, 0x3fe00000u);
    return p64_width_from_real(p64_real_mul(value, half_value));
}

// Halves a width and applies the original lower bound of one.
//
// Parameters:
//   - `width`: width to halve
//
// Returns: max(1, width / 2), retaining the source ordered-comparison behavior
P64Width p64_width_half_min_one(P64Width width)
{
    P64Real one = P64Real(0u, 0x3ff00000u);
    P64Real half_value = p64_width_to_real(p64_width_half(width));
    return p64_width_from_real(p64_real_lt(one, half_value) ? half_value : one);
}

// Computes the profile's working width with the original binary32 rate conversion.
//
// Parameters:
//   - `mode`: generated timing mode; zero selects the legacy profile
//   - `working_mhz`: requested working rate in MHz
//
// Returns: profile nominal width or the rounded/clamped rate-scaled width;
//   invalid modes return quiet NaN
P64Width p64_width_working(int mode, float working_mhz)
{
    P64Real clock = p64_profile_pixel_clock_exact_hz(mode);
    P64Real zero = P64Real(0u, 0u);
    if (!p64_real_gt(clock, zero))
        return p64_width_from_real(P64Real(0u, 0x7ff80000u));

    P64Real nominal = p64_profile_nominal_width(mode);
    if (!(working_mhz > 0.0))
        return p64_width_from_real(nominal);

    float requested_hz = working_mhz * 1.0e6;
    P64Real scaled = p64_real_mul(nominal, p64_real_from_f32(requested_hz));
    P64Real width = p64_real_div(scaled, clock);
    P64Real one = P64Real(0u, 0x3ff00000u);
    return p64_width_from_real(p64_real_lt(one, width) ? width : one);
}

// Selects output rate when positive, otherwise the working rate, then computes width.
//
// Parameters:
//   - `mode`: generated timing mode; zero selects the legacy profile
//   - `working_mhz`: requested working rate in MHz
//   - `output_mhz`: requested output rate in MHz
//
// Returns: the profile width computed with the selected rate
P64Width p64_width_output(int mode, float working_mhz, float output_mhz)
{
    float selected_mhz = output_mhz > 0.0 ? output_mhz : working_mhz;
    return p64_width_working(mode, selected_mhz);
}

// Computes ceil(width * height) with binary64 product rounding.
//
// Parameters:
//   - `width`: exact software binary64 width
//   - `height`: binary32 height promoted exactly before multiplication
//
// Returns: the ceiling converted to binary32; no caller-specific minimum is applied
float p64_uniform_length(P64Width width, float height)
{
    P64Real product = p64_real_mul(
        p64_width_to_real(width),
        p64_real_from_f32(height)
    );
    return p64_real_to_f32(p64_real_ceil(product));
}

// Computes generated profile storage length, preserving its legacy mode-zero path.
//
// Parameters:
//   - `mode`: generated timing mode; zero selects the legacy `ceil` path
//   - `height`: source height used to select progressive or interlaced timing
//   - `frame_count`: frame index used for field parity
//   - `field_odd`: field-selection value; values greater than one half toggle parity
//   - `width`: exact stored frame width
//   - `legacy`: mode-zero field-rate storage length
//
// Returns: the rounded storage length; invalid modes or heights return quiet NaN
float p64_profile_storage_length(
    int mode, float height, uint frame_count, float field_odd,
    P64Width width, float legacy)
{
    if (mode == 0)
        return ceil(legacy);

    uvec2 clock_bits;
    uvec2 scale_bits;
    if (!timing_profile_storage_factors_bits(
            mode, height, frame_count, field_odd, clock_bits, scale_bits))
        return p64_real_to_f32(P64Real(0u, 0x7ff80000u));

    P64Real samples = p64_real_div(
        p64_real_mul(
            P64Real(clock_bits.x, clock_bits.y),
            p64_width_to_real(width)
        ),
        P64Real(scale_bits.x, scale_bits.y)
    );
    return p64_real_to_f32(p64_real_ceil(samples));
}

// Packs a width into the established three-binary32 transport.
//
// Parameters:
//   - `width`: width to encode; exact round-trip is guaranteed for canonical
//     finite widths in [1, 2^31]
//
// Returns: high, middle and low binary32 components in the original rounding order
vec3 p64_width_pack(P64Width width)
{
    P64Real value = p64_width_to_real(width);
    float high = p64_real_to_f32(value);
    if (p64_real_is_nan(value) || p64_real_is_inf(value)
        || p64_real_is_inf(p64_real_from_f32(high)))
        return vec3(high, 0.0, 0.0);

    P64Real remainder = p64_real_sub(value, p64_real_from_f32(high));
    float middle = p64_real_to_f32(remainder);
    remainder = p64_real_sub(remainder, p64_real_from_f32(middle));
    float low = p64_real_to_f32(remainder);
    return vec3(high, middle, low);
}

// Reconstructs a width from its three binary32 transport components.
//
// Parameters:
//   - `parts`: high, middle and low components produced by `p64_width_pack`
//
// Returns: the result of the original separately rounded left-to-right additions
P64Width p64_width_unpack(vec3 parts)
{
    P64Real high = p64_real_from_f32(parts.x);
    P64Real middle = p64_real_from_f32(parts.y);
    P64Real low = p64_real_from_f32(parts.z);
    return p64_width_from_real(p64_real_add(p64_real_add(high, middle), low));
}

#endif
