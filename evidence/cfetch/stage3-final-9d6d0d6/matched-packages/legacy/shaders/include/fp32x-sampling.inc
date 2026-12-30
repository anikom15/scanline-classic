// Filename: fp32x-sampling.inc
//
// Copyright (C) 2026 W. M. Martinez
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.

#include "fp32x-expansion.inc"

#ifndef FP32X_SAMPLING_INC
#define FP32X_SAMPLING_INC

// A compensated input-sample tap origin.
//
// Fields:
//   - `floor_index`: exact input index at the start of the fractional interval
//   - `fraction`: exact or 2^-24-tolerated fractional input offset
//   - `nearest_index`: exact nearest input index
struct FP32X_SamplePosition {
    int floor_index;
    float fraction;
    float nearest_index;
};

// Computes a two-component remainder for an estimated integer sample origin.
//
// Parameters:
//   product: the main product term
//   product_error: the error in the main product term
//   shifted_product: the shifted product term
//   shifted_error: the error in the shifted product term
//   whole: the whole part of the quotient
//   output_width: the width of the output
//
// Returns:
//   the compensated remainder as an FP32X_Expansion
FP32X_Expansion fp32x_sampling_remainder(
    float product, float product_error,
    float shifted_product, float shifted_error,
    float whole, float output_width)
{
    precise float scaled = whole * output_width;
    precise float scaled_error = fma(whole, output_width, -scaled);
    FP32X_Expansion difference = fp32x_two_sum(product, -scaled);
    FP32X_Expansion shifted = fp32x_two_sum(difference.hi, shifted_product);
    precise float low = ((difference.lo - scaled_error) + product_error)
        + shifted_error + shifted.lo;
    return fp32x_two_sum(shifted.hi, low);
}

// Maps an output coordinate through an input/output width ratio.
//
// Parameters:
//   - `index`: nonnegative integral output index, at most 2^24
//   - `shift`: output-domain offset in [-1, 0]
//   - `input_width`, `output_width`: positive integral widths below 2^14
//
// Returns: true only in the checked, estimated-origin domain
bool fp32x_sample_position(
    float index, float shift, float input_width, float output_width,
    out FP32X_SamplePosition result)
{
    if (!(index >= 0.0 && index <= 16777216.0
            && index == floor(index)
            && shift >= -1.0 && shift <= 0.0 && shift >= -index
            && input_width >= 1.0 && input_width < 16384.0
            && input_width == floor(input_width)
            && output_width >= 1.0 && output_width < 16384.0))
        return false;
    precise float product = index * input_width;
    precise float product_error = fma(index, input_width, -product);
    precise float shifted_product = shift * input_width;
    precise float shifted_error = fma(shift, input_width, -shifted_product);
    precise float quotient_numerator = product + shifted_product;
    float whole = floor(quotient_numerator / output_width);
    if (!(whole >= 0.0 && whole < 4194303.0))
        return false;
    FP32X_Expansion remainder = fp32x_sampling_remainder(
        product, product_error, shifted_product, shifted_error, whole, output_width);
    if (remainder.hi < 0.0 || (remainder.hi == 0.0 && remainder.lo < 0.0))
        whole -= 1.0;
    else if (remainder.hi > output_width
            || (remainder.hi == output_width && remainder.lo >= 0.0))
        whole += 1.0;
    remainder = fp32x_sampling_remainder(
        product, product_error, shifted_product, shifted_error, whole, output_width);
    precise float initial_fraction = remainder.hi / output_width;
    precise float correction = (fma(-initial_fraction, output_width, remainder.hi) + remainder.lo)
        / output_width;
    float midpoint = output_width * 0.5;
    result.floor_index = int(whole);
    result.fraction = initial_fraction + correction;
    result.nearest_index = whole + float(remainder.hi > midpoint
        || (remainder.hi == midpoint && remainder.lo >= 0.0));
    return true;
}

#endif  // FP32X_SAMPLING_INC
