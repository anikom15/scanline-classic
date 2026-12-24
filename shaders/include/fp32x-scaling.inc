// Filename: fp32x-scaling.inc
//
// Copyright (C) 2026 W. M. Martinez
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.

#ifndef FP32X_SCALING_INC
#define FP32X_SCALING_INC

// Returns ceil(integer_factor * value), preserving the exact integer decision
// in the bounded raster domain.
//
// Supported domain: integer_factor is integral below 2^24; value is finite,
// integral below 2^31 and at least one. Overflow and subnormal expansion
// residuals are rejected or remain outside the checked domain.
//
// Parameters:
//   integer_factor: the integer multiplier
//   value: the value to be multiplied
//   result: the output of ceil(integer_factor * value)
//
// Returns:
//   true if the product was successfully computed and stored in result
//   false if the input values were out of bounds or the computation failed
bool fp32x_ceil_product(float integer_factor, float value, out float result)
{
    if (!(integer_factor >= 0.0 && integer_factor < 16777216.0
            && integer_factor == floor(integer_factor)
            && value >= 1.0 && value < 2147483648.0
            && !isinf(value) && !isnan(value)))
        return false;
    precise float product = integer_factor * value;
    if (isinf(product) || isnan(product) || product >= 2147483648.0)
        return false;
    precise float error = fma(integer_factor, value, -product);
    float candidate = ceil(product);
    for (int i = 0; i < 4; ++i) {
        if (!(candidate >= 0.0 && candidate < 2147483648.0))
            return false;
        precise float upper = candidate;
        precise float upper_error = fma(candidate, 1.0, -upper);
        if (product > upper || (product == upper && error > upper_error)) {
            candidate += 1.0;
            continue;
        }
        if (candidate > 0.0) {
            precise float lower = candidate - 1.0;
            precise float lower_error = fma(candidate - 1.0, 1.0, -lower);
            if (product < lower || (product == lower && error <= lower_error)) {
                candidate -= 1.0;
                continue;
            }
        }
        result = candidate;
        return true;
    }
    return false;
}

// Private 32-bit limbs for bounded RN64 operations. These represent binary64
// significands and exponents; they are implementation details, not an FP64 API.

bool fp32x_limb_ge(uvec2 a, uvec2 b)
{
    return a.y > b.y || (a.y == b.y && a.x >= b.x);
}

uvec2 fp32x_limb_sum(uvec2 a, uvec2 b)
{
    uint low = a.x + b.x;
    return uvec2(low, a.y + b.y + uint(low < a.x));
}

uvec2 fp32x_limb_sub(uvec2 a, uvec2 b)
{
    return uvec2(a.x - b.x, a.y - b.y - uint(a.x < b.x));
}

bool fp32x_limb_bit(uvec2 value, uint bit)
{
    if (bit < 32u)
        return ((value.x >> bit) & 1u) != 0u;
    return ((value.y >> (bit - 32u)) & 1u) != 0u;
}

uvec2 fp32x_limb_shift(uvec2 value)
{
    return uvec2(value.x << 1u, (value.y << 1u) | (value.x >> 31u));
}

uvec2 fp32x_float_limb(float value)
{
    uint bits = floatBitsToUint(value) & 0x7fffffffu;
    if (bits == 0u)
        return uvec2(0u);
    int exponent = int((bits >> 23u) & 255u) - 127;
    uint significand = (bits & 0x7fffffu) | 0x800000u;
    if (((bits >> 23u) & 255u) == 0u) {
        significand = bits & 0x7fffffu;
        exponent = -126;
        while ((significand & 0x800000u) == 0u && significand != 0u) {
            significand <<= 1u;
            --exponent;
        }
    }
    return uvec2(significand << 29u,
        (uint(exponent + 1023) << 20u) | ((significand >> 3u) & 0xfffffu));
}

uvec2 fp32x_limb_product(uvec2 significand, uint factor)
{
    uvec2 result = uvec2(0u);
    uvec2 component = uvec2(significand.x, significand.y);
    for (uint bit = 0u; bit < 24u; ++bit) {
        if ((factor & 1u) != 0u)
            result = fp32x_limb_sum(result, component);
        component = fp32x_limb_shift(component);
        factor >>= 1u;
    }
    return result;
}

uvec2 fp32x_scaled_limb(float width, uint clocks, uint nominal)
{
    if (clocks == 0u)
        return uvec2(0u);
    if (width == float(nominal))
        return fp32x_float_limb(float(clocks));
    uvec2 width_limb = fp32x_float_limb(width);
    uvec2 width_sig = uvec2(width_limb.x, (width_limb.y & 0xfffffu) | 0x100000u);
    int exponent = int((width_limb.y >> 20u) & 0x7ffu) - 1023;
    uvec2 numerator = fp32x_limb_product(width_sig, clocks);
    bool guard = false;
    bool sticky = false;
    while (numerator.y >= 0x200000u && exponent < 24) {
        sticky = sticky || guard;
        guard = (numerator.x & 1u) != 0u;
        numerator = uvec2((numerator.x >> 1u) | (numerator.y << 31u),
                          numerator.y >> 1u);
        ++exponent;
    }
    if (guard && (sticky || (numerator.x & 1u) != 0u))
        numerator = fp32x_limb_sum(numerator, uvec2(1u, 0u));
    uvec2 denominator = uvec2(nominal, 0u);
    int shifts = 0;
    while (shifts < 52 && !fp32x_limb_bit(denominator, 52u)) {
        denominator = fp32x_limb_shift(denominator);
        ++shifts;
    }
    exponent -= 52 - shifts;
    if (!fp32x_limb_ge(numerator, denominator)) {
        numerator = fp32x_limb_shift(numerator);
        --exponent;
    }
    uvec2 remainder = fp32x_limb_sub(numerator, denominator);
    uvec2 quotient = uvec2(0u, 0x100000u);
    for (int bit = 51; bit >= 0; --bit) {
        remainder = fp32x_limb_shift(remainder);
        if (fp32x_limb_ge(remainder, denominator)) {
            remainder = fp32x_limb_sub(remainder, denominator);
            if (bit < 32)
                quotient.x |= 1u << uint(bit);
            else
                quotient.y |= 1u << uint(bit - 32u);
        }
    }
    remainder = fp32x_limb_shift(remainder);
    if (fp32x_limb_ge(remainder, denominator)) {
        remainder = fp32x_limb_sub(remainder, denominator);
        if (remainder != uvec2(0u) || (quotient.x & 1u) != 0u)
            quotient = fp32x_limb_sum(quotient, uvec2(1u, 0u));
    }
    if (quotient.y == 0x200000u) {
        quotient = uvec2((quotient.x >> 1u) | (quotient.y << 31u), quotient.y >> 1u);
        ++exponent;
    }
    if (exponent < -1074)
        return uvec2(0u);
    return uvec2(quotient.x,
        (uint(exponent + 1023) << 20u) | (quotient.y & 0xfffffu));
}

uint fp32x_limb_ceil(uvec2 value)
{
    if (value == uvec2(0u))
        return 0u;
    int exponent = int((value.y >> 20u) & 0x7ffu) - 1023;
    if (exponent < 0)
        return 1u;
    uvec2 significand = uvec2(value.x, (value.y & 0xfffffu) | 0x100000u);
    uint shift = uint(52 - exponent);
    uint whole;
    if (shift >= 32u)
        whole = significand.y >> (shift - 32u);
    else
        whole = (significand.x >> shift) | (significand.y << (32u - shift));
    bool fractional = false;
    for (uint bit = 0u; bit < shift; ++bit)
        fractional = fractional || fp32x_limb_bit(significand, bit);
    uint boundary = whole + uint(fractional);
    return boundary < 16777216u ? boundary : 0xffffffffu;
}

// Computes ceil(clocks * width / nominal) by exact binary32 products and
// corrected integer division. This is not separately rounded binary64.
//
// Parameters:
//   clocks: the number of clock cycles
//   width: the width to scale
//   nominal: the nominal value for scaling
//   result: the output result after scaling
//
// Returns:
//   true if the computation was successful, false otherwise
bool fp32x_ceil_scaled(float clocks, float width, float nominal, out float result)
{
    if (!(clocks >= 0.0 && clocks < 16777216.0 && clocks == floor(clocks)
            && width >= 512.0 && width < 16384.0
            && nominal >= 1.0 && nominal < 16384.0 && nominal == floor(nominal)))
        return false;
    if (clocks == nominal && clocks > 0.0 && width >= 1.0 && !isinf(width)) {
        result = ceil(width);
        return true;
    }
    precise float product = clocks * width;
    precise float product_error = fma(clocks, width, -product);
    float candidate = ceil(product / nominal);
    for (int i = 0; i < 4; ++i) {
        if (!(candidate >= 0.0 && candidate < 16777216.0))
            return false;
        precise float upper = candidate * nominal;
        precise float upper_error = fma(candidate, nominal, -upper);
        if (product > upper || (product == upper && product_error > upper_error)) {
            candidate += 1.0;
            continue;
        }
        if (candidate > 0.0) {
            precise float lower = (candidate - 1.0) * nominal;
            precise float lower_error = fma(candidate - 1.0, nominal, -lower);
            if (product < lower || (product == lower && product_error <= lower_error)) {
                candidate -= 1.0;
                continue;
            }
        }
        result = candidate;
        return true;
    }
    return false;
}

uvec2 fp32x_limb_subtract(uvec2 a, uvec2 b)
{
    if (b == uvec2(0u))
        return a;
    int exponent = int((a.y >> 20u) & 0x7ffu) - 1023;
    int distance = exponent - (int((b.y >> 20u) & 0x7ffu) - 1023);
    uvec2 big = uvec2(a.x, (a.y & 0xfffffu) | 0x100000u);
    uvec2 small = uvec2(b.x, (b.y & 0xfffffu) | 0x100000u);
    for (int bit = 0; bit < 3; ++bit) {
        big = fp32x_limb_shift(big);
        small = fp32x_limb_shift(small);
    }
    bool sticky = false;
    for (int bit = 0; bit < min(distance, 56); ++bit) {
        sticky = sticky || (small.x & 1u) != 0u;
        small = uvec2((small.x >> 1u) | (small.y << 31u), small.y >> 1u);
    }
    if (sticky)
        small.x |= 1u;
    uvec2 difference = fp32x_limb_sub(big, small);
    if (difference == uvec2(0u))
        return uvec2(0u);
    for (int bit = 0; bit < 56 && !fp32x_limb_bit(difference, 55u); ++bit) {
        difference = fp32x_limb_shift(difference);
        --exponent;
    }
    bool round_up = (difference.x & 4u) != 0u
        && ((difference.x & 3u) != 0u || (difference.x & 8u) != 0u);
    for (int bit = 0; bit < 3; ++bit)
        difference = uvec2((difference.x >> 1u) | (difference.y << 31u), difference.y >> 1u);
    if (round_up)
        difference = fp32x_limb_sum(difference, uvec2(1u, 0u));
    if (difference.y == 0x200000u) {
        difference = uvec2((difference.x >> 1u) | (difference.y << 31u),
                           difference.y >> 1u);
        ++exponent;
    }
    return uvec2(difference.x,
        (uint(exponent + 1023) << 20u) | (difference.y & 0xfffffu));
}

uvec2 fp32x_limb_add64(uvec2 a, uvec2 b)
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
        big = fp32x_limb_shift(big);
        small = fp32x_limb_shift(small);
    }
    bool sticky = false;
    for (int bit = 0; bit < min(distance, 56); ++bit) {
        sticky = sticky || (small.x & 1u) != 0u;
        small = uvec2((small.x >> 1u) | (small.y << 31u), small.y >> 1u);
    }
    if (sticky)
        small.x |= 1u;
    uvec2 sum = fp32x_limb_sum(big, small);
    if (fp32x_limb_bit(sum, 56u)) {
        bool lost = (sum.x & 1u) != 0u;
        sum = uvec2((sum.x >> 1u) | (sum.y << 31u), sum.y >> 1u);
        if (lost)
            sum.x |= 1u;
        ++exponent;
    }
    bool round_up = (sum.x & 4u) != 0u
        && ((sum.x & 3u) != 0u || (sum.x & 8u) != 0u);
    for (int bit = 0; bit < 3; ++bit)
        sum = uvec2((sum.x >> 1u) | (sum.y << 31u), sum.y >> 1u);
    if (round_up)
        sum = fp32x_limb_sum(sum, uvec2(1u, 0u));
    if (sum.y == 0x200000u) {
        sum = uvec2((sum.x >> 1u) | (sum.y << 31u), sum.y >> 1u);
        ++exponent;
    }
    return uvec2(sum.x,
        (uint(exponent + 1023) << 20u) | (sum.y & 0xfffffu));
}

uvec2 fp32x_uint_limb(uint value)
{
    if (value == 0u)
        return uvec2(0u);
    int highest = 31;
    while (highest >= 0 && ((value >> uint(highest)) & 1u) == 0u)
        --highest;
    uint shift = uint(52 - highest);
    uvec2 significand;
    if (shift >= 32u)
        significand = uvec2(0u, value << (shift - 32u));
    else
        significand = uvec2(value << shift, value >> (32u - shift));
    return uvec2(significand.x,
        (uint(highest - 52 + 1023) << 20u) | (significand.y & 0xfffffu));
}

float fp32x_limb_to_f32(uvec2 magnitude)
{
    if (magnitude == uvec2(0u))
        return 0.0;
    int exponent = int((magnitude.y >> 20u) & 0x7ffu) - 1023;
    uvec2 significand = uvec2(magnitude.x,
        (magnitude.y & 0xfffffu) | 0x100000u);
    uint high = (significand.y << 3u) | (significand.x >> 29u);
    uint discarded = significand.x & 0x1fffffffu;
    bool round_up = discarded > 0x10000000u
        || (discarded == 0x10000000u && (high & 1u) != 0u);
    if (round_up)
        ++high;
    if (high == 0x1000000u) {
        high >>= 1u;
        ++exponent;
    }
    if (exponent > 127)
        return uintBitsToFloat(0x7f800000u);
    if (exponent < -126)
        return -0.0;
    uint bits = (uint(exponent + 127) << 23u)
        | (high & 0x7fffffu);
    return uintBitsToFloat(bits);
}

uvec2 fp32x_endpoint_limb(float width, float endpoint, uint nominal)
{
    if (endpoint == 0.0)
        return uvec2(0u);
    uint bits = floatBitsToUint(endpoint) & 0x7fffffffu;
    uint significand = (bits & 0x7fffffu) | 0x800000u;
    int power = int(bits >> 23u) - 127 - 23;
    uvec2 width_limb = fp32x_float_limb(width);
    uvec2 width_sig = uvec2(width_limb.x,
        (width_limb.y & 0xfffffu) | 0x100000u);
    int exponent = int((width_limb.y >> 20u) & 0x7ffu) - 1023 + power;

    uvec3 product = uvec3(0u);
    uvec3 component = uvec3(width_sig.x, width_sig.y, 0u);
    for (uint bit = 0u; bit < 24u; ++bit) {
        if ((significand & 1u) != 0u) {
            uint low = product.x + component.x;
            uint middle = product.y + component.y;
            uint carry = uint(middle < product.y);
            uint with_low_carry = middle + uint(low < product.x);
            product = uvec3(low, with_low_carry,
                product.z + component.z + carry + uint(with_low_carry < middle));
        }
        component = uvec3(component.x << 1u,
            (component.y << 1u) | (component.x >> 31u),
            (component.z << 1u) | (component.y >> 31u));
        significand >>= 1u;
    }
    uvec2 numerator = product.xy;
    bool guard = false;
    bool sticky = false;
    for (uint bit = 0u; bit < 24u && (product.z != 0u || product.y >= 0x200000u); ++bit) {
        sticky = sticky || guard;
        guard = (product.x & 1u) != 0u;
        product = uvec3((product.x >> 1u) | (product.y << 31u),
            (product.y >> 1u) | (product.z << 31u), product.z >> 1u);
        ++exponent;
    }
    numerator = product.xy;
    if (guard && (sticky || (numerator.x & 1u) != 0u))
        numerator = fp32x_limb_sum(numerator, uvec2(1u, 0u));

    uvec2 denominator = uvec2(nominal, 0u);
    int shifts = 0;
    while (shifts < 52 && !fp32x_limb_bit(denominator, 52u)) {
        denominator = fp32x_limb_shift(denominator);
        ++shifts;
    }
    exponent -= 52 - shifts;
    if (!fp32x_limb_ge(numerator, denominator)) {
        numerator = fp32x_limb_shift(numerator);
        --exponent;
    }
    uvec2 remainder = fp32x_limb_sub(numerator, denominator);
    uvec2 quotient = uvec2(0u, 0x100000u);
    for (int bit = 51; bit >= 0; --bit) {
        remainder = fp32x_limb_shift(remainder);
        if (fp32x_limb_ge(remainder, denominator)) {
            remainder = fp32x_limb_sub(remainder, denominator);
            if (bit < 32)
                quotient.x |= 1u << uint(bit);
            else
                quotient.y |= 1u << uint(bit - 32u);
        }
    }
    remainder = fp32x_limb_shift(remainder);
    if (fp32x_limb_ge(remainder, denominator)) {
        remainder = fp32x_limb_sub(remainder, denominator);
        if (remainder != uvec2(0u) || (quotient.x & 1u) != 0u)
            quotient = fp32x_limb_sum(quotient, uvec2(1u, 0u));
    }
    if (quotient.y == 0x200000u) {
        quotient = uvec2((quotient.x >> 1u) | (quotient.y << 31u),
                         quotient.y >> 1u);
        ++exponent;
    }
    return uvec2(quotient.x,
        (uint(exponent + 1023) << 20u) | (quotient.y & 0xfffffu));
}

// Returns float(R(R(R(clocks*width)/nominal)-stored)).
//
// Supported: width in [1,2^31], clocks/final boundaries below 2^24,
// nominal in [1,2^24), and stored == ceil(physical start).
//
// Parameters:
//   clocks: the number of clock cycles
//   width: the width to scale
//   nominal: the nominal value for scaling
//   stored: the stored value to compare against
//   result: the output residual after scaling
//
// Returns:
//   true if the computation was successful, false otherwise
bool fp32x_scaled_residual_rn64(
    uint clocks, float width, uint nominal, uint stored, out float result)
{
    if (!(width >= 1.0 && width < 2147483648.0 && !isinf(width)
            && clocks < 16777216u && nominal > 0u && nominal < 16777216u
            && stored < 16777216u))
        return false;
    uvec2 physical = fp32x_scaled_limb(width, clocks, nominal);
    uint physical_ceil = fp32x_limb_ceil(physical);
    if (physical_ceil == 0xffffffffu || physical_ceil != stored)
        return false;
    if (physical == uvec2(0u))
        return stored == 0u;
    int exponent = int((physical.y >> 20u) & 0x7ffu) - 1023;
    uvec2 significand = uvec2(physical.x,
        (physical.y & 0xfffffu) | 0x100000u);
    if (exponent >= 0) {
        uint shift = uint(52 - exponent);
        uvec2 remainder = uvec2(0u);
        for (uint bit = 0u; bit < shift; ++bit) {
            if (fp32x_limb_bit(significand, bit)) {
                if (bit < 32u)
                    remainder.x |= 1u << bit;
                else
                    remainder.y |= 1u << (bit - 32u);
            }
        }
        if (remainder == uvec2(0u)) {
            result = 0.0;
            return true;
        }
        uvec2 unit = shift < 32u
            ? uvec2(1u << shift, 0u)
            : uvec2(0u, 1u << (shift - 32u));
        uvec2 delta = fp32x_limb_subtract(unit, remainder);
        result = -fp32x_limb_to_f32(delta);
        return true;
    }
    result = fp32x_limb_to_f32(physical) - float(stored);
    return true;
}

// Returns the ceiling of
// R(R(R(clocks*width)/nominal)+R(R(endpoint*width)/nominal)).
//
// Endpoints are zero or in [2^-20,2^24); width is in [1,2^31].
//
// Parameters:
//   clocks: the number of clock cycles
//   width: the width to scale
//   nominal: the nominal value for scaling
//   endpoint: the endpoint value for scaling
//   result: the output ceiling after scaling
//
// Returns:
//   true if the computation was successful, false otherwise
bool fp32x_ceil_sum_scaled_rn64(
    uint clocks, float width, uint nominal, float endpoint, out uint result)
{
    if (!(width >= 1.0 && width < 2147483648.0 && !isinf(width)
            && clocks < 16777216u && nominal > 0u && nominal < 16777216u
            && (endpoint == 0.0
                || (endpoint >= 0.00000095367431640625 && endpoint < 16777216.0))))
        return false;
    uvec2 start = fp32x_scaled_limb(width, clocks, nominal);
    uvec2 offset = fp32x_endpoint_limb(width, endpoint, nominal);
    uvec2 sum = fp32x_limb_add64(start, offset);
    result = fp32x_limb_ceil(sum);
    return result != 0xffffffffu;
}

#endif // FP32X_SCALING_INC
