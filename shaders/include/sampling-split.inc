// Filename: sampling-split.inc
//
// Copyright (C) 2026 W. M. Martinez
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.

#ifndef SAMPLING_SPLIT_INC
#define SAMPLING_SPLIT_INC

// Adds two binary32 values as a two-component expansion.
//
// Parameters:
//   - `a`, `b`: finite values whose sum and rounding error are representable
//
// Returns: rounded sum and its rounding error
vec2 sampling_split_sum(float a, float b)
{
    precise float hi = a + b;
    precise float virtual_b = hi - a;
    precise float lo = (a - (hi - virtual_b)) + (b - virtual_b);
    return vec2(hi, lo);
}

// Computes the compensated remainder for a candidate integer sample origin.
//
// Parameters:
//   - `product`, `product_error`: two-component integer-index/input-width product
//   - `shifted_product`, `shifted_error`: two-component shift/input-width product
//   - `whole`, `output_width`: candidate origin and positive output width
//
// Returns: a two-component remainder
vec2 sampling_split_remainder(float product, float product_error,
    float shifted_product, float shifted_error, float whole, float output_width)
{
    precise float scaled = whole * output_width;
    precise float scaled_error = fma(whole, output_width, -scaled);
    vec2 difference = sampling_split_sum(product, -scaled);
    vec2 shifted = sampling_split_sum(difference.x, shifted_product);
    precise float low = ((difference.y - scaled_error) + product_error)
        + shifted_error + shifted.y;
    return sampling_split_sum(shifted.x, low);
}

// Maps a split output coordinate through a width ratio.
//
// Parameters:
//   - `integer_index`: nonnegative integral output index, at most 2^24
//   - `shift`: output-domain offset in [-1, 0] that keeps the index nonnegative
//   - `input_width`, `output_width`: positive widths below 2^14; input is integral
//   - `index`, `fraction`, `nearest`: input tap origin, fraction and nearest index
//
// Returns: true when the inputs and estimated origin are within the bounded domain
bool sampling_split_position(float integer_index, float shift,
    float input_width, float output_width, out int index, out float fraction, out float nearest)
{
    if (!(integer_index >= 0.0 && integer_index <= 16777216.0
            && integer_index == floor(integer_index)
            && shift >= -1.0 && shift <= 0.0 && shift >= -integer_index
            && input_width >= 1.0 && input_width < 16384.0
            && input_width == floor(input_width)
            && output_width >= 1.0 && output_width < 16384.0))
        return false;
    precise float product = integer_index * input_width;
    precise float product_error = fma(integer_index, input_width, -product);
    precise float shifted_product = shift * input_width;
    precise float shifted_error = fma(shift, input_width, -shifted_product);
    precise float quotient_numerator = product + shifted_product;
    float whole = floor(quotient_numerator / output_width);
    if (!(whole >= 0.0 && whole < 4194303.0))
        return false;
    vec2 remainder = sampling_split_remainder(
        product, product_error, shifted_product, shifted_error, whole, output_width);
    if (remainder.x < 0.0 || (remainder.x == 0.0 && remainder.y < 0.0))
        whole -= 1.0;
    else if (remainder.x > output_width
            || (remainder.x == output_width && remainder.y >= 0.0))
        whole += 1.0;
    remainder = sampling_split_remainder(
        product, product_error, shifted_product, shifted_error, whole, output_width);
    precise float initial_fraction = remainder.x / output_width;
    precise float correction = (fma(-initial_fraction, output_width, remainder.x) + remainder.y)
        / output_width;
    float midpoint = output_width * 0.5;
    index = int(whole);
    fraction = initial_fraction + correction;
    nearest = whole + float(remainder.x > midpoint
        || (remainder.x == midpoint && remainder.y >= 0.0));
    return true;
}

#endif  // SAMPLING_SPLIT_INC
