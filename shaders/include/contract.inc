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
#include "frame-width-transport.inc"
#include "contract-storage.inc"
#include "p64-phase.inc"

#ifndef CONTRACT_INC
#define CONTRACT_INC

// Returns the total number of stored clock samples in one line.
float contract_clocks_per_line(int mode)
{
    return timing_profile_clocks_per_line(mode);
}

// Computes the uniform framed-raster storage length.
//
// Parameters:
//   - `frame_width`: exact row width
//   - `frame_height`: binary32 frame height
//
// Returns: ceil(frame_width * frame_height), rounded to binary32
float contract_data_length(P64Width frame_width, float frame_height)
{
    return p64_uniform_length(frame_width, frame_height);
}

// Computes uniform storage from the authoritative binary32 width.
//
// Parameters:
//   - `frame_width`: binary32 row width
//   - `frame_height`: binary32 frame height
//
// Returns: ceil(frame_width * frame_height), rounded to binary32
float contract_data_length(float frame_width, float frame_height)
{
    return p64_uniform_length(p64_width_from_f32(frame_width), frame_height);
}

// Binary64 compatibility adapter for the uniform framed-raster storage length.
float contract_data_length(double frame_width, float frame_height)
{
    return contract_data_length(frame_width_from_double(frame_width), frame_height);
}

// Computes generated profile storage length using the software width API.
//
// Parameters:
//   - `mode`: generated timing mode; zero selects the legacy `ceil` path
//   - `height`: source height used to select progressive or interlaced timing
//   - `frame_count`: frame index used for field parity
//   - `field_odd`: field-selection value; values greater than one half toggle parity
//   - `width`: exact row width
//   - `legacy`: mode-zero storage length
//
// Returns: the rounded storage length; invalid modes or heights return NaN
float contract_profile_storage_length(
    int mode, float height, uint frame_count, float field_odd,
    P64Width width, float legacy)
{
    return p64_profile_storage_length(mode, height, frame_count, field_odd, width, legacy);
}

// Computes generated profile storage from the authoritative binary32 width.
//
// Parameters:
//   - `mode`: generated timing mode; zero selects the legacy `ceil` path
//   - `height`: source height used to select progressive or interlaced timing
//   - `frame_count`: frame index used for field parity
//   - `field_odd`: field-selection value; values greater than one half toggle parity
//   - `width`: binary32 row width
//   - `legacy`: mode-zero storage length
//
// Returns: the rounded storage length; invalid modes or heights return NaN
float contract_profile_storage_length(
    int mode, float height, uint frame_count, float field_odd,
    float width, float legacy)
{
    return p64_profile_storage_length(mode, height, frame_count, field_odd,
        p64_width_from_f32(width), legacy);
}

// Binary64 compatibility adapter for generated profile storage length.
float contract_profile_storage_length(
    int mode, float height, uint frame_count, float field_odd,
    double width, float legacy)
{
    return contract_profile_storage_length(
        mode, height, frame_count, field_odd, frame_width_from_double(width), legacy);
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
// Mode 0 uses the supplied legacy field rate; invalid modes or subframe counts
// return NaN.
float contract_subframe_field_rate(
    int mode, float source_height, uint frame_count, float field_odd,
    uint total_subframes, float legacy_field_rate)
{
    return p64_subframe_field_rate(
        mode, source_height, frame_count, field_odd, total_subframes, legacy_field_rate);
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

// Returns the full frame height, including both fields when interlaced.
float contract_full_frame_height(int mode, float source_height, uint frame_count, float field_odd)
{
    float height = timing_profile_v_freq(mode, source_height, frame_count, field_odd, 59.94);
    return timing_profile_full_frame_height(mode, source_height, height);
}

// Returns the horizontal line frequency in Hz.
float contract_h_frequency(int mode)
{
    return timing_profile_horizontal_frequency_hz(mode);
}

// Physical field durations are independent of stored raster geometry.
float contract_initial_subcarrier_phase_frac(
    int mode, float source_height, uint frame_count, float field_odd,
    float phase_zero, vec3 receiver_carrier_parts)
{
    return p64_initial_subcarrier_phase_frac(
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
    return p64_sample_geometry(mode, selected).x;
}

// Computes the nominal output-stage line duration without narrowing its width.
//
// Parameters:
//   - `mode`: generated timing mode
//   - `dsp_working_fs`: working sample rate in MHz; non-positive values select the profile rate
//   - `dsp_output_fs`: output sample rate in MHz; non-positive values select the working rate
//
// Returns: the output-stage width as a P64Width
P64Width contract_output_frame_width_p64(int mode, float dsp_working_fs, float dsp_output_fs)
{
    return p64_width_output(mode, dsp_working_fs, dsp_output_fs);
}

// Binary64 compatibility adapter for the nominal output-stage line duration.
double contract_output_frame_width(int mode, float dsp_working_fs, float dsp_output_fs)
{
    return frame_width_to_double(
        contract_output_frame_width_p64(mode, dsp_working_fs, dsp_output_fs));
}

// Returns the output-stage sample rate in Hz.
float contract_output_sample_rate(int mode, float dsp_working_fs, float dsp_output_fs)
{
    float selected = dsp_output_fs > 0.0 ? dsp_output_fs : dsp_working_fs;
    return p64_sample_geometry(mode, selected).y;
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
    return p64_sample_geometry(mode, dsp_working_fs).x;
}

// Computes the nominal working-stage line duration without narrowing its width.
//
// Parameters:
//   - `mode`: generated timing mode
//   - `dsp_working_fs`: working sample rate in MHz; non-positive values select the profile rate
//
// Returns: the working-stage width as a P64Width
P64Width contract_working_frame_width_p64(int mode, float dsp_working_fs)
{
    return p64_width_working(mode, dsp_working_fs);
}

// Binary64 compatibility adapter for the nominal working-stage line duration.
double contract_working_frame_width(int mode, float dsp_working_fs)
{
    return frame_width_to_double(contract_working_frame_width_p64(mode, dsp_working_fs));
}

// Returns the working-stage sample rate in Hz.
float contract_working_sample_rate(int mode, float dsp_working_fs)
{
    return p64_sample_geometry(mode, dsp_working_fs).y;
}

#endif  // CONTRACT_INC
