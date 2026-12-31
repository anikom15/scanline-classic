#include "pseudo64-profile-raster.inc"

uvec2 experiment_clamp_shift_right(uvec2 value)
{
    return uvec2((value.x >> 1u) | (value.y << 31u), value.y >> 1u);
}

// Add nonnegative, finite normal binary64 values, including guard, round and sticky bits.
uvec2 experiment_clamp_add(uvec2 a, uvec2 b)
{
    if (a == uvec2(0u))
        return b;
    if (b == uvec2(0u))
        return a;
    if (a.y < b.y || (a.y == b.y && a.x < b.x)) {
        uvec2 temporary = a;
        a = b;
        b = temporary;
    }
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
    uvec2 sum = experiment_sum(big, small);
    if (experiment_bit(sum, 56u)) {
        bool lost = (sum.x & 1u) != 0u;
        sum = experiment_clamp_shift_right(sum);
        if (lost)
            sum.x |= 1u;
        ++exponent;
    }
    bool round_up = (sum.x & 4u) != 0u && ((sum.x & 3u) != 0u || (sum.x & 8u) != 0u);
    for (int bit = 0; bit < 3; ++bit)
        sum = experiment_clamp_shift_right(sum);
    if (round_up)
        sum = experiment_sum(sum, uvec2(1u, 0u));
    if (sum.y == 0x200000u) {
        sum = experiment_clamp_shift_right(sum);
        ++exponent;
    }
    return uvec2(sum.x, (uint(exponent + 1023) << 20u) | (sum.y & 0xfffffu));
}

bool experiment_clamp_offset(uvec2 width, uint nominal, float value, out uvec2 offset)
{
    uint bits = floatBitsToUint(value);
    uint magnitude = bits & 0x7fffffffu;
    if (magnitude == 0u) {
        offset = uvec2(0u);
        return true;
    }
    if ((bits & 0x80000000u) != 0u || magnitude < 0x35800000u
        || magnitude >= floatBitsToUint(16777216.0))
        return false;
    uint significand = (magnitude & 0x7fffffu) | 0x800000u;
    int power = int(magnitude >> 23u) - 127 - 23;
    offset = experiment_geometry_scaled_width_power(width, significand, nominal, power, true);
    return offset != uvec2(0xffffffffu);
}

bool experiment_profile_clamp_with_width(int mode, float rate, float height, uint frame, float field,
    uint line, float first, float end, bool adjusted, float scalar_width, out uvec2 window)
{
    uint rate_bits = floatBitsToUint(rate);
    uint rate_magnitude = rate_bits & 0x7fffffffu;
    if ((rate_magnitude != 0u && ((rate_bits & 0x80000000u) != 0u
        || rate_magnitude < floatBitsToUint(0.001) || rate_magnitude >= 0x7f800000u))
        || isnan(height) || isinf(height) || !(height > 0.0)
        || isnan(field) || isinf(field) || line >= 16777215u)
        return false;
    uint nominal_bits;
    uvec2 clock;
    if (!experiment_width_profile(mode, nominal_bits, clock))
        return false;
    uint nominal = uint(uintBitsToFloat(nominal_bits));
    uint clocks;
    uint next_clocks;
    if (mode == 0) {
        if (line + 1u > 16777215u / nominal)
            return false;
        clocks = line * nominal;
        next_clocks = clocks + nominal;
    } else {
        ExperimentGeometry geometry;
        if (!experiment_geometry_profile(mode, height, frame, field, geometry)
            || line >= uint(ceil(geometry.lines)))
            return false;
        clocks = experiment_geometry_clock_start(line, geometry);
        next_clocks = experiment_geometry_clock_start(line + 1u, geometry);
    }
    if (clocks >= 16777216u || next_clocks >= 16777216u)
        return false;
    vec3 parts;
    uvec2 working = experiment_profile_width(mode, rate, 0.0, false, clock, parts);
    if (adjusted)
        working = experiment_geometry_unpack_width(vec3(scalar_width, 0.0, 0.0));
    if (working.y < 0x3ff00000u || working.y > 0x41e00000u
        || (working.y == 0x41e00000u && working.x != 0u))
        return false;
    uint range_start = mode == 0 ? experiment_geometry_boundary(working, line, 1u)
                                 : experiment_geometry_boundary(working, clocks, nominal);
    uint range_end = mode == 0 ? experiment_geometry_boundary(working, line + 1u, 1u)
                               : experiment_geometry_boundary(working, next_clocks, nominal);
    uvec2 start = experiment_geometry_scaled_width_impl(working, clocks, nominal, true);
    uvec2 first_offset;
    uvec2 end_offset;
    if (range_start == 0xffffffffu || range_end == 0xffffffffu || start == uvec2(0xffffffffu)
        || !experiment_clamp_offset(working, nominal, first, first_offset)
        || !experiment_clamp_offset(working, nominal, end, end_offset))
        return false;
    uint first_sample = experiment_geometry_ceil_scaled(experiment_clamp_add(start, first_offset));
    uint end_sample = experiment_geometry_ceil_scaled(experiment_clamp_add(start, end_offset));
    if (first_sample == 0xffffffffu || end_sample == 0xffffffffu)
        return false;
    window = uvec2(max(range_start, first_sample), min(range_end, end_sample));
    return true;
}

bool experiment_profile_clamp(int mode, float rate, float height, uint frame, float field,
    uint line, float first, float end, out uvec2 window)
{
    return experiment_profile_clamp_with_width(mode, rate, height, frame, field,
        line, first, end, false, 0.0, window);
}
