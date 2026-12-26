// Filename: contract.inc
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

// Contract-oriented timing getters.
// Public API rule: each getter is independent and can be called directly.
// `contract_*` helpers must not call other `contract_*` helpers; use profile
// values or derive the result directly.
// Shader timing calculations must use these profile-based operations instead
// of interpreting frontend frame-rate or frame-delta uniforms themselves.
// `contract_field()` intentionally returns the unbounded frame count as float.
// `contract_initial_subcarrier_phase_frac()` describes field-dependent carrier
// phase for downstream reconstruction only; it must not be
// used to shift the packed storage grid in `frameh.slang`, which should remain
// anchored to geometry and integer line carry.
// A preset may explicitly disable the color subcarrier; in that case the
// underlying timing helpers return `sc_freq_hz == 0.0`, and callers must either
// tolerate that directly or clamp only to a minimum safe value when a positive
// frequency is mathematically required.

#include "common.inc"
#include "timing-profiles.inc"
#include "sample-geometry.inc"
#include "contract-storage.inc"
#include "phase.inc"

#ifndef CONTRACT_INC
#define CONTRACT_INC

// Returns the total number of stored clock samples in one line.
//
// Parameters:
//   - `mode`: generated timing mode
//
// Returns: the total number of stored clock samples in one line
float contract_clocks_per_line(int mode)
{
    return timing_profile_clocks_per_line(mode);
}

// Computes generated profile storage from the authoritative binary32 width.
//
// Parameters:
//   - `mode`: generated timing mode
//   - `height`: source height used to select progressive or interlaced timing
//   - `frame_count`: frame index used for field parity
//   - `field_odd`: field-selection value; values greater than one half toggle parity
//   - `width`: binary32 row width
//
// Returns: the rounded storage length, or NaN for invalid mode/height, invalid
//   width, out-of-bound results, or an exceptional field with an unknown width.
//   Arbitrary widths outside the shipped domains are not certified.
float contract_profile_storage_length(
    int mode, float height, uint frame_count, float field_odd,
    float width)
{
    vec4 geometry = timing_profile_storage_geometry(mode, height, frame_count, field_odd);
    float nominal = timing_profile_clocks_per_line(mode);
    if (!(geometry.x > 0.0 && nominal > 0.0 && width >= 1.0 && !isinf(width)))
        return uintBitsToFloat(0x7fc00000u);
    if (width == nominal)
        return geometry.x;
    if (geometry.y > 0.0) {
        float lines = geometry.y * 0.5;
        precise float product = width * lines;
        if (!(product < 16777216.0
                || (product == 16777216.0 && fma(width, lines, -product) <= 0.0)))
            return uintBitsToFloat(0x7fc00000u);
        float half_width = width * 0.5;
        float whole = floor(half_width);
        precise float integral = geometry.y * whole;
        precise float fractional = geometry.y * (half_width - whole);
        return integral + ceil(fractional);
    }
    vec4 sd = timing_profile_sd_sample_geometry(mode);
    if (width == sd.x)
        return geometry.z;
    if (width == sd.z)
        return geometry.w;
    return uintBitsToFloat(0x7fc00000u);
}

// Pack the field in either pixel or working samples into a nearly square
// power-of-two grid, independently of allocation size.
float contract_pixel_packed_width(float data_length)
{
    return exp2(ceil(log2(sqrt(max(ceil(data_length), 1.0)))));
}

// Returns the current field index as an unbounded float.
float contract_field(uint frame_count)
{
    return float(frame_count);
}

// Field zero follows the selected profile; FIELD_ODD reverses it.
float contract_field_parity(int mode, uint frame_count, float field_odd)
{
    float profile_first_odd = timing_profile_first_field_odd(mode, 0.0);
    if (!(profile_first_odd == 0.0 || profile_first_odd == 1.0))
        return uintBitsToFloat(0x7fc00000u);
    uint reversed = (field_odd > 0.5) ? 1u : 0u;
    return float((frame_count % 2u + uint(profile_first_odd) + reversed) % 2u);
}

// Returns the current field's storage height in lines.
float contract_frame_height(int mode, float source_height, uint frame_count, float field_odd)
{
    return timing_profile_v_freq(mode, source_height, frame_count, field_odd, 59.94);
}

// Returns the current field rate multiplied by the number of shader subframes.
//
// Parameters:
//   - `mode`: generated timing mode
//   - `source_height`: source height used to select the scan mode
//   - `frame_count`: frame index used for field parity
//   - `field_odd`: field-selection value; values greater than one half toggle parity
//   - `total_subframes`: shader subframe count, from 1 through 16
//
// Returns: the rounded field rate, or NaN for invalid inputs or missing lookup data
float contract_subframe_field_rate(
    int mode, float source_height, uint frame_count, float field_odd,
    uint total_subframes)
{
    float invalid = uintBitsToFloat(0x7fc00000u);
    if (mode <= 0 || total_subframes == 0u || total_subframes > 16u)
        return invalid;

    float scan_mode = timing_profile_v_mode(mode, source_height, 5.0);
    float first_odd = timing_profile_first_field_odd(mode, 0.0);
    if (!(scan_mode == 5.0 || scan_mode == 6.0)
        || !(first_odd == 0.0 || first_odd == 1.0))
        return invalid;

    uint odd = (frame_count % 2u + uint(first_odd)
        + (field_odd > 0.5 ? 1u : 0u)) % 2u;
    uint index = (scan_mode > 5.5 ? 2u : 0u) + odd;
    uvec4 numerators = timing_profile_field_clock_numerators(mode);
    uvec4 denominators = timing_profile_field_clock_denominators(mode);
    if (numerators[index] == 0u || denominators[index] != 1u)
        return invalid;
    return uintBitsToFloat(timing_profile_subframe_field_rate_bits(
        mode, numerators[index], total_subframes));
}

// Returns the stored clock-domain line width in samples.
float contract_frame_width(int mode)
{
    return timing_profile_clocks_per_line(mode);
}

// Returns the framed-signal sample rate emitted by `frameh.slang`.
float contract_fs_original(int mode)
{
    return timing_profile_pixel_clock_hz(mode);
}

// Returns the full frame height from a previously computed field height.
float contract_full_frame_height_for_field(int mode, float source_height, float field_height)
{
    return timing_profile_full_frame_height(mode, source_height, field_height);
}

// Returns the full frame height, including both fields when interlaced.
float contract_full_frame_height(int mode, float source_height, uint frame_count, float field_odd)
{
    float field_height = contract_frame_height(mode, source_height, frame_count, field_odd);
    return contract_full_frame_height_for_field(mode, source_height, field_height);
}

// Returns the horizontal line frequency in Hz.
float contract_h_frequency(int mode)
{
    return timing_profile_horizontal_frequency_hz(mode);
}

// Computes the field-dependent initial subcarrier phase.
//
// Parameters:
//   - `mode`: generated timing mode
//   - `source_height`: selects progressive or interlaced timing
//   - `frame_count`: zero-based frame index
//   - `field_odd`: values greater than one half toggle the first-field parity
//   - `phase_zero`: phase offset in degrees, restricted to [-180, 180]
//   - `receiver_carrier_parts`: integral decimal MHz limbs below 11 MHz, with
//     quarter-Hz precision, or a negative first component for the profile carrier
//
// Returns: fractional cycles, or quiet NaN for unsupported inputs
float contract_initial_subcarrier_phase_frac(
    int mode, float source_height, uint frame_count, float field_odd,
    float phase_zero, vec3 receiver_carrier_parts)
{
    return phase_initial_subcarrier(
        mode, source_height, frame_count, field_odd, phase_zero, receiver_carrier_parts);
}

// Returns 1.0 for interlaced timings and 0.0 otherwise.
float contract_is_interlaced(int mode, float source_height)
{
    float v_mode = timing_profile_v_mode(mode, source_height, 5.0);
    if (!(v_mode == 5.0 || v_mode == 6.0))
        return uintBitsToFloat(0x7fc00000u);
    return v_mode > 5.5 ? 1.0 : 0.0;
}

// Returns the adjusted output-stage width in binary32 samples.
//
// Parameters:
//   - `mode`: generated timing mode
//   - `dsp_working_fs`: working sample rate in MHz; non-positive values select the profile rate
//   - `dsp_output_fs`: output sample rate in MHz; non-positive values select the working rate
//
// Returns: the selected scalar width, or NaN for invalid geometry
float contract_output_frame_width_f32(int mode, float dsp_working_fs, float dsp_output_fs)
{
    float selected = dsp_output_fs > 0.0 ? dsp_output_fs : dsp_working_fs;
    return sample_geometry(mode, selected).x;
}

// Returns the output-stage sample rate in Hz.
float contract_output_sample_rate(int mode, float dsp_working_fs, float dsp_output_fs)
{
    float selected = dsp_output_fs > 0.0 ? dsp_output_fs : dsp_working_fs;
    return sample_geometry(mode, selected).y;
}

// Returns the pixel clock in Hz for the selected timing configuration.
float contract_pixel_clock(int mode)
{
    return timing_profile_pixel_clock_hz(mode);
}

// Returns the subcarrier frequency in Hz or 0.0 if the subcarrier is disabled.
float contract_subcarrier_freq_hz(int mode)
{
    return timing_profile_subcarrier_hz(mode);
}

// Returns the adjusted working-stage width in binary32 samples.
//
// Parameters:
//   - `mode`: generated timing mode
//   - `dsp_working_fs`: working sample rate in MHz; non-positive values select the profile rate
//
// Returns: the scalar width, or NaN for invalid geometry
float contract_working_frame_width_f32(int mode, float dsp_working_fs)
{
    return sample_geometry(mode, dsp_working_fs).x;
}

// Returns the working-stage sample rate in Hz.
float contract_working_sample_rate(int mode, float dsp_working_fs)
{
    return sample_geometry(mode, dsp_working_fs).y;
}

#endif  // CONTRACT_INC
