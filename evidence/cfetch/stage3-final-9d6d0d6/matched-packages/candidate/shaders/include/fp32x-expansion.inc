// Filename: fp32x-expansion.inc
//
// Copyright (C) 2026 W. M. Martinez
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.

#ifndef FP32X_EXPANSION_INC
#define FP32X_EXPANSION_INC

// A rounded binary32 value and the residual that recovers its unrounded
// expansion. Both fields are exact only for the documented finite, no-overflow
// preconditions below.
struct FP32X_Expansion {
    float hi;
    float lo;
};

// Adds finite binary32 operands with round-to-nearest-even ordering.
//
// Parameters:
//   - `a`, `b`: finite values with representable rounded sum and residual
//
// Returns: the rounded sum and residual; subnormals require backend support
FP32X_Expansion fp32x_two_sum(float a, float b)
{
    precise float hi = a + b;
    precise float virtual_b = hi - a;
    precise float lo = (a - (hi - virtual_b)) + (b - virtual_b);
    return FP32X_Expansion(hi, lo);
}

// Multiplies finite binary32 operands with round-to-nearest-even ordering.
//
// Parameters:
//   - `a`, `b`: finite values with representable rounded product and residual
//
// Returns: the rounded product and residual; subnormals require backend support
FP32X_Expansion fp32x_two_product(float a, float b)
{
    precise float hi = a * b;
    precise float lo = fma(a, b, -hi);
    return FP32X_Expansion(hi, lo);
}

#endif  // FP32X_EXPANSION_INC
