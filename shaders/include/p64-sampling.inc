#include "p64-width.inc"

#ifndef P64_SAMPLING_INC
#define P64_SAMPLING_INC

// Result of mapping one output-domain coordinate into the input sample domain.
//
// Fields:
//   - `floor_index`: exact signed integer floor used as the input tap origin
//   - `fraction`: binary32 fractional distance from `floor_index`, in [0, 1)
//   - `nearest_index`: binary32 representation of floor(position + 0.5)
struct P64SamplePosition {
    int floor_index;
    float fraction;
    float nearest_index;
};

// Computes the separately rounded output-to-input width ratio.
//
// Parameters:
//   - `output_width`: exact positive output frame width
//   - `input_width`: exact input frame width; values below one use one
//
// Returns: the ratio rounded to binary32 after binary64 division
float p64_filter_delta(P64Width output_width, P64Width input_width)
{
    P64Real one = P64Real(0u, 0x3ff00000u);
    P64Real input_value = p64_width_to_real(input_width);
    P64Real denominator = p64_real_lt(input_value, one) ? one : input_value;
    P64Real ratio = p64_real_div(p64_width_to_real(output_width), denominator);
    return p64_real_to_f32(ratio);
}

// Converts a nonnegative integral value below 2^31 to a signed integer.
//
// Parameters:
//   - `value`: nonnegative integral binary64 value in [0, 2^31)
//
// Returns: the exact signed 32-bit integer
int p64_sample_floor_to_i32(P64Real value)
{
    int exponent = int((value.hi >> 20u) & 0x7ffu) - 1023;
    if (exponent < 0)
        return 0;

    uint significand_high = (value.hi & 0x000fffffu) | 0x00100000u;
    int shift = 52 - exponent;
    uint integer_value = shift >= 32
        ? significand_high >> uint(shift - 32)
        : (significand_high << uint(32 - shift)) | (value.lo >> uint(shift));
    return int(integer_value);
}

// Computes a sample floor, fractional offset and nearest index.
//
// Parameters:
//   - `field_output_index`: nonnegative output-domain index whose mapped floor is below 2^31
//   - `input_frame_width`: exact positive input frame width
//   - `output_frame_width`: exact positive output frame width
//
// Returns: source floor index, binary32 fraction and binary32 nearest index
P64SamplePosition p64_sample_position(
    P64Real field_output_index, P64Width input_frame_width,
    P64Width output_frame_width)
{
    P64Real input_sample_position = p64_real_div(
        p64_real_mul(field_output_index, p64_width_to_real(input_frame_width)),
        p64_width_to_real(output_frame_width));
    P64Real input_position_floor = p64_real_floor(input_sample_position);
    P64Real nearest_position = p64_real_floor(p64_real_add(
        input_sample_position, p64_real_from_f32(0.5)));
    return P64SamplePosition(
        p64_sample_floor_to_i32(input_position_floor),
        p64_real_to_f32(p64_real_sub(input_sample_position, input_position_floor)),
        p64_real_to_f32(nearest_position));
}

// Computes display sampling while preserving field-index addition order.
//
// Parameters:
//   - `line_start`: nonnegative output line start
//   - `output_x`: nonnegative output sample coordinate
//   - `row_shift_output`: output-domain deskew offset; combined index must be nonnegative
//   - `input_frame_width`: exact positive input frame width
//   - `output_frame_width`: exact positive output frame width
//
// Returns: source floor index, binary32 fraction and binary32 nearest index
P64SamplePosition p64_display_sample_position(
    float line_start, float output_x, float row_shift_output,
    P64Width input_frame_width, P64Width output_frame_width)
{
    P64Real field_output_index = p64_real_add(
        p64_real_add(
            p64_real_from_f32(line_start),
            p64_real_from_f32(output_x)),
        p64_real_from_f32(row_shift_output));
    return p64_sample_position(
        field_output_index, input_frame_width, output_frame_width);
}

// Computes bandlimit sampling from the original binary32 field index.
//
// Parameters:
//   - `field_output_index`: nonnegative binary32 output-domain index
//   - `input_frame_width`: exact positive input frame width
//   - `output_frame_width`: exact positive output frame width
//
// Returns: source floor index, binary32 fraction and binary32 nearest index
P64SamplePosition p64_bandlimit_sample_position(
    float field_output_index, P64Width input_frame_width,
    P64Width output_frame_width)
{
    return p64_sample_position(
        p64_real_from_f32(field_output_index),
        input_frame_width, output_frame_width);
}

#endif
