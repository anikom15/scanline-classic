// Experimental SFC active-video phase with separately rounded binary64 operations.
#include "pseudo64-profile-phase.inc"
#include "pseudo64-clamp.inc"

uvec2 experiment_famicom_float64(float value)
{
    uint bits = floatBitsToUint(value) & 0x7fffffffu;
    if (bits == 0u)
        return uvec2(0u);
    uint exponent_bits = (bits >> 23u) & 255u;
    int exponent = exponent_bits == 0u ? -126 : int(exponent_bits) - 127;
    uint significand = bits & 0x7fffffu;
    if (exponent_bits != 0u)
        significand |= 0x800000u;
    else {
        for (int bit = 0; bit < 23 && (significand & 0x800000u) == 0u; ++bit) {
            significand <<= 1u;
            --exponent;
        }
    }
    return uvec2(significand << 29u, (uint(exponent + 1023) << 20u)
                  | ((significand & 0x7fffffu) >> 3u));
}

uvec2 experiment_famicom_subtract(uvec2 a, uvec2 b)
{
    if (b == uvec2(0u))
        return a;
    int exponent = int((a.y >> 20u) & 0x7ffu) - 1023;
    int distance = exponent - (int((b.y >> 20u) & 0x7ffu) - 1023);
    uvec2 big = uvec2(a.x, (a.y & 0xfffffu) | 0x100000u);
    uvec2 small = uvec2(b.x, (b.y & 0xfffffu) | 0x100000u);
    for (int bit = 0; bit < 3; ++bit) {
        big = experiment_width_shift(big);
        small = experiment_width_shift(small);
    }
    bool sticky = false;
    for (int bit = 0; bit < min(distance, 56); ++bit) {
        sticky = sticky || (small.x & 1u) != 0u;
        small = experiment_clamp_shift_right(small);
    }
    if (sticky)
        small.x |= 1u;
    uvec2 difference = experiment_sub(big, small);
    if (difference == uvec2(0u))
        return uvec2(0u);
    for (int bit = 0; bit < 56 && !experiment_bit(difference, 55u); ++bit) {
        difference = experiment_width_shift(difference);
        --exponent;
    }
    bool round_up = (difference.x & 4u) != 0u
        && ((difference.x & 3u) != 0u || (difference.x & 8u) != 0u);
    for (int bit = 0; bit < 3; ++bit)
        difference = experiment_clamp_shift_right(difference);
    if (round_up)
        difference = experiment_sum(difference, uvec2(1u, 0u));
    if (difference.y == 0x200000u) {
        difference = experiment_clamp_shift_right(difference);
        ++exponent;
    }
    return uvec2(difference.x, (uint(exponent + 1023) << 20u)
                              | (difference.y & 0xfffffu));
}

float experiment_famicom_fraction(uvec2 value)
{
    int exponent = int((value.y >> 20u) & 0x7ffu) - 1023;
    uint shift = uint(52 - exponent);
    uvec2 significand = uvec2(value.x, (value.y & 0xfffffu) | 0x100000u);
    uvec2 remainder;
    uvec2 denominator;
    if (shift >= 32u) {
        uint high_shift = shift - 32u;
        remainder = uvec2(significand.x, significand.y & ((1u << high_shift) - 1u));
        denominator = uvec2(0u, 1u << high_shift);
    } else {
        remainder = uvec2(significand.x & ((1u << shift) - 1u), 0u);
        denominator = uvec2(1u << shift, 0u);
    }
    return experiment_ratio_float(remainder, denominator);
}

// Caller restricts mode to the four SFC timing modes.
uvec2 experiment_famicom_carrier(int mode)
{
    return mode == 2 ? uvec2(0xaaaaaaabu, 0x3fcaaaaau)
                     : uvec2(0x55555555u, 0x3fc55555u);
}

bool experiment_famicom_phase(int mode, float height, uint frame, float field,
                              float offset, uint sample_index, uint line, bool pal,
                              out float initial, out float phase)
{
    if (mode < 1 || mode > 4 || sample_index < 24u || sample_index >= 16777216u)
        return false;
    initial = experiment_profile_phase(mode, height, frame, field, offset, vec3(-1.0));
    if (isnan(initial) || isinf(initial) || initial < 0.0 || initial > 1.0)
        return false;
    uvec2 ratio = experiment_famicom_carrier(mode);
    uvec2 value = experiment_geometry_scaled_width_impl(ratio, sample_index, 1u, true);
    value = experiment_clamp_add(value, experiment_famicom_float64(initial));
    float phase_offset = pal ? -75.0 / 360.0 : -60.0 / 360.0;
    // The active-sample lower bound makes the carrier product larger than the offset.
    value = experiment_famicom_subtract(value, experiment_famicom_float64(phase_offset));
    float fraction = experiment_famicom_fraction(value);
    phase = fract(fraction * (pal && (line & 1u) != 0u ? -1.0 : 1.0));
    return true;
}
