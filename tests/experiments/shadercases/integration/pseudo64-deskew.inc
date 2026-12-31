#include "pseudo64-profile-raster.inc"

bool experiment_deskew(uvec2 width, uint clocks, uint nominal, uint stored,
                       out uvec2 physical, out uint offset_bits)
{
    physical = experiment_geometry_scaled_width_impl(width, clocks, nominal, true);
    uint boundary = experiment_geometry_ceil_scaled(physical);
    if (boundary == 0xffffffffu || boundary != stored)
        return false;
    offset_bits = 0u;
    if (physical == uvec2(0u))
        return true;

    int exponent = int((physical.y >> 20u) & 0x7ffu) - 1023;
    uvec2 significand = uvec2(physical.x, (physical.y & 0xfffffu) | 0x100000u);
    uint shift;
    uvec2 delta;
    if (exponent < 0) {
        // Round 1 - physical to binary64 before rounding the residual to binary32.
        shift = 53u;
        uint discarded = uint(-1 - exponent);
        bool guard = false;
        bool sticky = false;
        for (uint bit = 0u; bit < discarded; ++bit) {
            sticky = sticky || guard;
            guard = (significand.x & 1u) != 0u;
            significand = uvec2((significand.x >> 1u) | (significand.y << 31u), significand.y >> 1u);
        }
        if (guard && (sticky || (significand.x & 1u) != 0u))
            significand = experiment_sum(significand, uvec2(1u, 0u));
        delta = experiment_sub(uvec2(0u, 0x200000u), significand);
    } else {
        shift = uint(52 - exponent);
        uvec2 remainder = uvec2(0u);
        for (uint bit = 0u; bit < shift; ++bit) {
            if (experiment_bit(significand, bit)) {
                if (bit < 32u)
                    remainder.x |= 1u << bit;
                else
                    remainder.y |= 1u << (bit - 32u);
            }
        }
        if (remainder == uvec2(0u))
            return true;
        uvec2 unit = shift < 32u ? uvec2(1u << shift, 0u) : uvec2(0u, 1u << (shift - 32u));
        delta = experiment_sub(unit, remainder);
    }
    int highest = 52;
    while (highest > 0 && !experiment_bit(delta, uint(highest)))
        --highest;
    uint mantissa = 0u;
    for (int bit = 0; bit < 24; ++bit) {
        int source = highest - bit;
        if (source >= 0 && experiment_bit(delta, uint(source)))
            mantissa |= 1u << uint(23 - bit);
    }
    int discarded = highest - 23;
    if (discarded > 0) {
        bool guard = experiment_bit(delta, uint(discarded - 1));
        bool sticky = false;
        for (int bit = 0; bit < discarded - 1; ++bit)
            sticky = sticky || experiment_bit(delta, uint(bit));
        if (guard && (sticky || (mantissa & 1u) != 0u))
            ++mantissa;
    }
    int result_exponent = highest - int(shift);
    if (mantissa == 0x1000000u) {
        mantissa >>= 1u;
        ++result_exponent;
    }
    offset_bits = 0x80000000u | (uint(result_exponent + 127) << 23u) | (mantissa & 0x7fffffu);
    return true;
}
