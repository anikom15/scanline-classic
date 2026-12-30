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
// Supported domain: integer_factor is integral at most 2^24; value is finite,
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
    if (!(integer_factor >= 0.0 && integer_factor <= 16777216.0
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

// Computes ceil(clocks * width / nominal) by exact binary32 products and
// corrected integer division. This is not separately rounded binary64.
// The supported width range is [1, 16384).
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
            && width >= 1.0 && width < 16384.0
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

// Bounded physical H-sync deskew residual.
bool fp32x_hsync_deskew(float clocks, float nominal, float width, float stored,
    out float result)
{
    if (!(clocks >= 0.0 && clocks < 16777216.0 && clocks == floor(clocks)
            && nominal >= 1.0 && nominal < 16777216.0 && nominal == floor(nominal)
            && width >= 1.0 && width < 2147483648.0 && !isinf(width) && !isnan(width)
            && stored >= 0.0 && stored < 16777216.0 && stored == floor(stored)))
        return false;
    precise float line = roundEven(clocks / nominal);
    precise float remainder = fma(-line, nominal, clocks);
    precise float major = fma(line, width, -stored);
    precise float ratio = width / nominal;
    result = fma(remainder, ratio, major);
    return !isinf(result) && !isnan(result);
}

// Direct FP32 clamp window boundary: the start and endpoint are scaled and
// rounded separately, then their sum is ceiled.
bool fp32x_ceil_sum_scaled(uint clocks, float width, uint nominal, float endpoint,
    out uint result)
{
    if (!(width >= 1.0 && width < 2147483648.0 && !isinf(width) && !isnan(width)
            && clocks < 16777216u && nominal > 0u && nominal < 16777216u
            && (endpoint == 0.0
                || (endpoint >= 0.00000095367431640625 && endpoint < 16777216.0))))
        return false;
    precise float start = float(clocks) * width;
    start = start / float(nominal);
    precise float offset = (endpoint * width) / float(nominal);
    precise float sum = start + offset;
    float boundary = ceil(sum);
    if (isinf(boundary) || isnan(boundary) || boundary < 0.0
            || boundary >= 16777216.0)
        return false;
    result = uint(boundary);
    return true;
}

#endif // FP32X_SCALING_INC
