#include "../unit/pseudo64-mod.inc"

uvec2 experiment_modezero_shift(uvec2 value)
{
    return uvec2(value.x << 1u, (value.y << 1u) | (value.x >> 31u));
}

// Mode zero, 59.94f field height, and an output rate in the supported 0-300 MHz range.
uint experiment_modezero_uniform_length(float rate, bool half_width)
{
    precise float fs = rate > 0.0 ? rate * 1.0e6 : 13500000.0;
    if (fs < 8192.0)
        return 60u;
    uint bits = floatBitsToUint(fs);
    uint mantissa = (bits & 0x7fffffu) | 0x800000u;
    int shift = int((bits >> 23u) & 255u) - 150;
    uvec2 numerator = uvec2(0u);
    uvec2 factor = uvec2(249660697u, 0u);
    for (int bit = 0; bit < 24; ++bit) {
        if ((mantissa & 1u) != 0u)
            numerator = experiment_sum(numerator, factor);
        factor = experiment_modezero_shift(factor);
        mantissa >>= 1u;
    }
    uvec2 denominator = uvec2(0x42400000u, 15u);
    for (int bit = 0; bit < max(shift, 0); ++bit)
        numerator = experiment_modezero_shift(numerator);
    for (int bit = 0; bit < max(-shift, 0) + int(half_width); ++bit)
        denominator = experiment_modezero_shift(denominator);
    uvec2 remainder = uvec2(0u);
    uint quotient = 0u;
    for (int bit = 63; bit >= 0; --bit) {
        remainder = experiment_modezero_shift(remainder);
        remainder.x |= uint(experiment_bit(numerator, uint(bit)));
        if (experiment_ge(remainder, denominator)) {
            remainder = experiment_sub(remainder, denominator);
            if (bit >= 24)
                return 0xffffffffu;
            quotient |= 1u << uint(bit);
        }
    }
    return max(quotient + uint(remainder != uvec2(0u)), 60u);
}
