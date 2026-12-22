// Test-only nonuniform raster boundaries; all sample boundaries must be below 2^24.
#include "pseudo64-profile-width.inc"
#include "pseudo64-geometry-data.inc"

// Decode an exact three-float transport value in the supported [1, 2^31] range.
uvec2 experiment_geometry_unpack_width(vec3 parts)
{
    uint first = floatBitsToUint(parts.x);
    int exponent = int((first >> 23u) & 255u) - 127;
    uvec2 significand = uvec2(first << 30u, ((first & 0x7fffffu) | 0x800000u) >> 2u);
    for (int i = 1; i < 3; ++i) {
        uint bits = floatBitsToUint(parts[i]);
        uint magnitude = bits & 0x7fffffffu;
        if (magnitude == 0u)
            continue;
        int shift = 30 + int(magnitude >> 23u) - 127 - exponent;
        uint mantissa = (magnitude & 0x7fffffu) | 0x800000u;
        uvec2 component;
        if (shift < 0)
            component = uvec2(mantissa >> uint(-shift), 0u);
        else if (shift < 32)
            component = uvec2(mantissa << uint(shift), shift == 0 ? 0u : mantissa >> uint(32 - shift));
        else
            component = uvec2(0u, mantissa << uint(shift - 32));
        significand = (bits & 0x80000000u) != 0u
            ? experiment_sub(significand, component) : experiment_sum(significand, component);
    }
    if (significand.y < 0x200000u) {
        --exponent;
    } else {
        significand = uvec2((significand.x >> 1u) | (significand.y << 31u), significand.y >> 1u);
    }
    return uvec2(significand.x, (uint(exponent + 1023) << 20u) | (significand.y & 0xfffffu));
}

uvec3 experiment_geometry_add(uvec3 a, uvec3 b)
{
    uint low = a.x + b.x;
    uint middle = a.y + b.y;
    uint carry = uint(middle < a.y);
    uint with_low_carry = middle + uint(low < a.x);
    return uvec3(low, with_low_carry, a.z + b.z + carry + uint(with_low_carry < middle));
}

uvec3 experiment_geometry_product(uvec2 significand, uint clocks)
{
    uvec3 result = uvec3(0u);
    uvec3 factor = uvec3(significand, 0u);
    for (int bit = 0; bit < 24; ++bit) {
        if ((clocks & 1u) != 0u)
            result = experiment_geometry_add(result, factor);
        factor = uvec3(factor.x << 1u, (factor.y << 1u) | (factor.x >> 31u),
                       (factor.z << 1u) | (factor.y >> 31u));
        clocks >>= 1u;
    }
    return result;
}

uint experiment_geometry_clock_start(uint line, ExperimentGeometry geometry)
{
    uint pairs = line / 2u;
    uint clocks = pairs * (geometry.odd + geometry.even) + (line % 2u) * geometry.odd;
    if (geometry.exception_line != 0u && line >= geometry.exception_line)
        clocks = uint(int(clocks) + geometry.exception_delta);
    return clocks;
}

// Rounded binary64 ratio; optionally preserve the sub-unit result rather than its boundary sentinel.
uvec2 experiment_geometry_scaled_width_power(uvec2 width, uint clocks, uint nominal,
                                             int power, bool preserve_small)
{
    if (clocks == 0u)
        return uvec2(0u);
    uvec2 significand = uvec2(width.x, (width.y & 0xfffffu) | 0x100000u);
    int exponent = int((width.y >> 20u) & 0x7ffu) - 1023 + power;
    uvec3 product = experiment_geometry_product(significand, clocks);
    bool guard = false;
    bool sticky = false;
    for (int bit = 0; bit < 24 && (product.z != 0u || product.y >= 0x200000u); ++bit) {
        sticky = sticky || guard;
        guard = (product.x & 1u) != 0u;
        product = uvec3((product.x >> 1u) | (product.y << 31u),
                        (product.y >> 1u) | (product.z << 31u), product.z >> 1u);
        ++exponent;
    }
    uvec2 numerator = product.xy;
    if (guard && (sticky || (numerator.x & 1u) != 0u))
        numerator = experiment_sum(numerator, uvec2(1u, 0u));
    if (numerator.y == 0x200000u) {
        numerator = uvec2((numerator.x >> 1u) | (numerator.y << 31u), numerator.y >> 1u);
        ++exponent;
    }
    uvec2 denominator = uvec2(nominal, 0u);
    int shifts = 0;
    for (int bit = 0; bit < 52 && !experiment_bit(denominator, 52u); ++bit) {
        denominator = experiment_width_shift(denominator);
        ++shifts;
    }
    exponent -= 52 - shifts;
    if (!experiment_ge(numerator, denominator)) {
        numerator = experiment_width_shift(numerator);
        --exponent;
    }
    if (exponent < 0 && !preserve_small)
        return uvec2(0u, 0xfffffffeu);
    if (exponent >= 24)
        return uvec2(0xffffffffu);
    uvec2 remainder = experiment_sub(numerator, denominator);
    uvec2 quotient = uvec2(0u, 0x100000u);
    for (int bit = 51; bit >= 0; --bit) {
        remainder = experiment_width_shift(remainder);
        if (experiment_ge(remainder, denominator)) {
            remainder = experiment_sub(remainder, denominator);
            if (bit < 32)
                quotient.x |= 1u << uint(bit);
            else
                quotient.y |= 1u << uint(bit - 32);
        }
    }
    remainder = experiment_width_shift(remainder);
    if (experiment_ge(remainder, denominator)) {
        remainder = experiment_sub(remainder, denominator);
        if (remainder != uvec2(0u) || (quotient.x & 1u) != 0u)
            quotient = experiment_sum(quotient, uvec2(1u, 0u));
    }
    if (quotient.y == 0x200000u) {
        quotient = uvec2((quotient.x >> 1u) | (quotient.y << 31u), quotient.y >> 1u);
        ++exponent;
        if (exponent >= 24)
            return uvec2(0xffffffffu);
    }
    return uvec2(quotient.x, (uint(exponent + 1023) << 20u) | (quotient.y & 0xfffffu));
}

uvec2 experiment_geometry_scaled_width_impl(uvec2 width, uint clocks, uint nominal, bool preserve_small)
{
    return experiment_geometry_scaled_width_power(width, clocks, nominal, 0, preserve_small);
}

uvec2 experiment_geometry_scaled_width(uvec2 width, uint clocks, uint nominal)
{
    return experiment_geometry_scaled_width_impl(width, clocks, nominal, false);
}

uint experiment_geometry_ceil_scaled(uvec2 value)
{
    if (value == uvec2(0u))
        return 0u;
    if (value == uvec2(0u, 0xfffffffeu))
        return 1u;
    if (value == uvec2(0xffffffffu))
        return 0xffffffffu;
    int exponent = int((value.y >> 20u) & 0x7ffu) - 1023;
    if (exponent < 0)
        return 1u;
    uvec2 quotient = uvec2(value.x, (value.y & 0xfffffu) | 0x100000u);
    uint shift = uint(52 - exponent);
    uint whole = shift >= 32u ? quotient.y >> (shift - 32u)
                              : (quotient.x >> shift) | (quotient.y << (32u - shift));
    bool fractional = false;
    for (uint bit = 0u; bit < shift; ++bit)
        fractional = fractional || experiment_bit(quotient, bit);
    uint boundary = whole + uint(fractional);
    return boundary < 16777216u ? boundary : 0xffffffffu;
}

// Return the rounded-up sample boundary, or 0xffffffff when outside the tested domain.
uint experiment_geometry_boundary(uvec2 width, uint clocks, uint nominal)
{
    return experiment_geometry_ceil_scaled(experiment_geometry_scaled_width(width, clocks, nominal));
}

uint experiment_geometry_start(uvec2 width, ExperimentGeometry geometry, uint line)
{
    return experiment_geometry_boundary(width, experiment_geometry_clock_start(line, geometry), geometry.nominal);
}

uvec2 experiment_geometry_position(uvec2 width, ExperimentGeometry geometry, uint sample_index)
{
    uint low = 0u;
    uint high = uint(ceil(geometry.lines)) - 1u;
    while (low < high) {
        uint middle = (low + high + 1u) / 2u;
        uint start = experiment_geometry_start(width, geometry, middle);
        if (start == 0xffffffffu)
            return uvec2(0xffffffffu);
        if (start <= sample_index)
            low = middle;
        else
            high = middle - 1u;
    }
    uint start = experiment_geometry_start(width, geometry, low);
    return uvec2(sample_index - start, low);
}

uvec2 experiment_geometry_uniform_position(uvec2 width, uint sample_index)
{
    uint low = 0u;
    uint high = sample_index;
    while (low < high) {
        uint middle = (low + high + 1u) / 2u;
        uint start = experiment_geometry_boundary(width, middle, 1u);
        if (start == 0xffffffffu || start > sample_index)
            high = middle - 1u;
        else
            low = middle;
    }
    return uvec2(sample_index - experiment_geometry_boundary(width, low, 1u), low);
}
