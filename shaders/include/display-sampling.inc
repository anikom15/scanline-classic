// Filename: display-sampling.inc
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

#include "fp32x-sampling.inc"

#ifndef DISPLAY_SAMPLING_INC
#define DISPLAY_SAMPLING_INC

// Display source tap origin, fractional offset and nearest input sample.
//
// Fields:
//   - `floor_index`: source index at the start of the fractional interval
//   - `fraction`: fractional source-sample offset
//   - `nearest_index`: nearest source-sample index
struct DisplaySamplePosition {
    int floor_index;
    float fraction;
    float nearest_index;
};

// Maps an SD 2:1 or unshifted equal-width display coordinate to input samples.
//
// Parameters:
//   - `line_start`, `output_x`: nonnegative integer output coordinates
//   - `shift`: binary32 output-domain deskew offset
//   - `output_length`: integral field length, at most 2^24
//   - `input_width`, `output_width`: widths with a 2:1 or unshifted 1:1 ratio
//   - `in_field`: receives whether the shifted coordinate lies in the field
//   - `position`: receives the mapped position when the coordinate is in field
//
// Returns: true when the inputs are in the supported fixed-ratio domain
bool display_fixed_sample_position(
    float line_start, float output_x, float shift, float output_length,
    float input_width, float output_width, out bool in_field, out DisplaySamplePosition position)
{
    if (!(line_start >= 0.0 && line_start == floor(line_start)
            && output_x >= 0.0 && output_x == floor(output_x)
            && line_start <= 16777216.0 && output_x <= 16777216.0
            && output_length >= 1.0 && output_length <= 16777216.0
            && output_length == floor(output_length)
            && output_width >= 1.0 && !isinf(input_width) && !isinf(output_width)
            && (input_width == output_width * 2.0
                || (input_width == output_width && shift == 0.0))
            && !isnan(shift) && !isinf(shift)))
        return false;
    int integer_index = int(line_start) + int(output_x);
    if (integer_index > 16777216)
        return false;
    float index = float(integer_index);
    in_field = shift >= -index && shift < output_length - index;
    if (!in_field)
        return true;
    int scale = input_width == output_width ? 1 : 2;
    float scaled_shift = shift * float(scale);
    float shift_floor = floor(scaled_shift);
    int source_floor = integer_index * scale + int(shift_floor);
    float fraction = scaled_shift - shift_floor;
    position = DisplaySamplePosition(source_floor, fraction,
        float(source_floor + int(fraction >= 0.5)));
    return true;
}

// Maps an adjusted-width VGA display coordinate into the input sample domain.
//
// Parameters:
//   - `line_start`, `output_x`: nonnegative integer output coordinates
//   - `shift`: output-domain deskew offset in [-1, 0]
//   - `output_length`: integral field length, at most 2^24
//   - `input_width`, `output_width`: input and output frame widths
//   - `in_field`: receives whether the shifted coordinate lies in the field
//   - `position`: receives the mapped position when the coordinate is in field
//
// Returns: true when the inputs are in the supported sampling domain
bool display_vga_sample_position(
    float line_start, float output_x, float shift, float output_length,
    float input_width, float output_width, out bool in_field, out DisplaySamplePosition position)
{
    if (!(line_start >= 0.0 && line_start == floor(line_start)
            && output_x >= 0.0 && output_x == floor(output_x)
            && line_start <= 16777216.0 && output_x <= 16777216.0
            && output_length >= 1.0 && output_length <= 16777216.0
            && output_length == floor(output_length)
            && shift >= -1.0 && shift <= 0.0))
        return false;
    int integer_index = int(line_start) + int(output_x);
    if (integer_index > 16777216)
        return false;
    float index = float(integer_index);
    in_field = shift >= -index && shift < output_length - index;
    if (!in_field)
        return true;
    FP32X_SamplePosition mapped;
    if (!fp32x_sample_position(index, shift, input_width, output_width, mapped))
        return false;
    position.floor_index = mapped.floor_index;
    position.fraction = mapped.fraction;
    position.nearest_index = mapped.nearest_index;
    return true;
}

// Maps a display coordinate for a working-to-output ratio `ratio_num / ratio_den` from the
// allowed set 1, 4/3, 3/2 and 2. The source position is `(output index + shift) * ratio`,
// computed by `fp32x_sample_position` with the ratio's numerator and denominator as its widths.
// Its floor and nearest indices are exact; its fraction is exact or within 2^-24.
//
// Limits:
//   - `shift` is in [-1, 0], as for the VGA sampler. A larger offset needs its whole part moved
//     into the index by the caller; this function rejects it.
//   - The index is at most 2^21 - 1 and `output_length` at most 2^21, the working texture size.
//     Source positions then stay below 2^22, the bound of `fp32x_sample_position`.
//
// Parameters:
//   - `line_start`, `output_x`: nonnegative integer output coordinates
//   - `shift`: binary32 output-domain offset in [-1, 0]
//   - `output_length`: integral field length, at most 2^21
//   - `ratio_num`, `ratio_den`: the ratio as integers, from the allowed set
//   - `in_field`: receives whether the shifted coordinate lies in the field
//   - `position`: receives the mapped position when the coordinate is in field
//
// Returns: true when the inputs are in the supported domain
bool display_ratio_sample_position(
    float line_start, float output_x, float shift, float output_length,
    int ratio_num, int ratio_den, out bool in_field, out DisplaySamplePosition position)
{
    bool ratio_supported = (ratio_num == 1 && ratio_den == 1)
        || (ratio_num == 4 && ratio_den == 3)
        || (ratio_num == 3 && ratio_den == 2)
        || (ratio_num == 2 && ratio_den == 1);
    if (!(ratio_supported
            && line_start >= 0.0 && line_start == floor(line_start)
            && output_x >= 0.0 && output_x == floor(output_x)
            && line_start <= 2097151.0 && output_x <= 2097151.0
            && output_length >= 1.0 && output_length <= 2097152.0
            && output_length == floor(output_length)
            && shift >= -1.0 && shift <= 0.0))
        return false;
    int integer_index = int(line_start) + int(output_x);
    if (integer_index > 2097151)
        return false;
    float index = float(integer_index);
    in_field = shift >= -index && shift < output_length - index;
    if (!in_field)
        return true;
    FP32X_SamplePosition mapped;
    if (!fp32x_sample_position(index, shift, float(ratio_num), float(ratio_den), mapped))
        return false;
    position = DisplaySamplePosition(mapped.floor_index, mapped.fraction, mapped.nearest_index);
    return true;
}

#endif  // DISPLAY_SAMPLING_INC
