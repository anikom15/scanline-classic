#include "p64-real.inc"
#include "p64-profile.inc"
#include "timing-profile-reference.inc"
#include "timing-properties.inc"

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

// Computes generated profile storage length.
//
// Parameters:
//   - `mode`: generated timing mode
//   - `height`: source height used to select progressive or interlaced timing
//   - `frame_count`: frame index used for field parity
//   - `field_odd`: field-selection value; values greater than one half toggle parity
//   - `width`: exact stored frame width
//
// Returns: the rounded storage length; invalid modes or heights return quiet NaN
float p64_profile_storage_length(
    int mode, float height, uint frame_count, float field_odd,
    P64Width width)
{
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

#endif
