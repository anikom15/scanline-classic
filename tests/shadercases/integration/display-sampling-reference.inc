// Test-only replacement for display-sampling.inc using the former P64 mapping.
// Defining its include guard lets filter fixtures compare against that mapping.
#include "p64-sampling.inc"

#define DISPLAY_SAMPLING_INC

// Reference source tap origin, fractional offset and nearest input sample.
//
// Fields:
//   - `floor_index`: source index at the start of the fractional interval
//   - `fraction`: fractional source-sample offset, rounded to binary32
//   - `nearest_index`: nearest source-sample index, represented as binary32
struct DisplaySamplePosition {
    int floor_index;
    float fraction;
    float nearest_index;
};

// Maps a display coordinate with the former P64 sampling arithmetic.
//
// Parameters:
//   - `line_start`, `output_x`: nonnegative output-domain coordinates
//   - `shift`: output-domain deskew offset
//   - `output_length`: output field length
//   - `input_width`, `output_width`: positive input and output frame widths
//   - `in_field`: receives whether the shifted coordinate lies in the field
//   - `position`: receives the mapped position only when in field; its floor
//     must be below 2^31
//
// Returns: always true; this reference does not validate its inputs
bool display_fixed_sample_position(
    float line_start, float output_x, float shift, float output_length,
    float input_width, float output_width, out bool in_field, out DisplaySamplePosition position)
{
    P64Real field_index = p64_real_add(
        p64_real_add(p64_real_from_f32(line_start), p64_real_from_f32(output_x)),
        p64_real_from_f32(shift));
    in_field = !p64_real_lt(field_index, P64Real(0u, 0u))
        && !p64_real_ge(field_index, p64_real_from_f32(output_length));
    if (in_field) {
        P64SamplePosition old = p64_display_sample_position(
            line_start, output_x, shift,
            p64_width_from_f32(input_width), p64_width_from_f32(output_width));
        position = DisplaySamplePosition(old.floor_index, old.fraction, old.nearest_index);
    }
    return true;
}

// Maps a 2:1 display coordinate with the former P64 mapping. Only the 2:1 ratio had a former
// mapping, so every other ratio is rejected here, as the production sampler rejects it for
// other rate pairs.
//
// Parameters:
//   - `line_start`, `output_x`: nonnegative output-domain coordinates
//   - `shift`: output-domain deskew offset
//   - `output_length`: output field length
//   - `ratio_num`, `ratio_den`: the working-to-output ratio; only 2 and 1 are accepted
//   - `in_field`: receives whether the shifted coordinate lies in the field
//   - `position`: receives the mapped position only when in field
//
// Returns: false for any ratio other than 2:1; otherwise true
bool display_ratio_sample_position(
    float line_start, float output_x, float shift, float output_length,
    int ratio_num, int ratio_den, out bool in_field, out DisplaySamplePosition position)
{
    if (ratio_num != 2 || ratio_den != 1)
        return false;
    return display_fixed_sample_position(line_start, output_x, shift, output_length,
        2.0, 1.0, in_field, position);
}

// Uses the same former P64 mapping for adjusted-width VGA display sampling.
//
// Parameters:
//   - `line_start`, `output_x`: nonnegative output-domain coordinates
//   - `shift`: output-domain deskew offset
//   - `output_length`: output field length
//   - `input_width`, `output_width`: positive input and output frame widths
//   - `in_field`: receives whether the shifted coordinate lies in the field
//   - `position`: receives the mapped position only when in field; its floor
//     must be below 2^31
//
// Returns: always true; this reference does not validate its inputs
bool display_vga_sample_position(
    float line_start, float output_x, float shift, float output_length,
    float input_width, float output_width, out bool in_field, out DisplaySamplePosition position)
{
    return display_fixed_sample_position(line_start, output_x, shift, output_length,
        input_width, output_width, in_field, position);
}
