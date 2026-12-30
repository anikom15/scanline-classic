// Filename: contract-timing.inc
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

#include "timing-properties.inc"

#ifndef CONTRACT_TIMING_INC
#define CONTRACT_TIMING_INC

// Contract getters are independent and derive timing from profile APIs rather
// than frontend frame-rate or frame-delta uniforms. Do not call another
// `contract_*` getter from these functions. A disabled subcarrier remains 0 Hz.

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

// Returns the unbounded frame count as a float.
//
// Parameters:
//   - `frame_count`: zero-based frame index
//
// Returns: the unbounded frame count as a float
float contract_field(uint frame_count)
{
    return float(frame_count);
}

// Returns field zero's selected profile parity, reversed by FIELD_ODD.
//
// Parameters:
//   - `mode`: generated timing mode
//   - `frame_count`: zero-based frame index
//   - `field_odd`: values greater than one half reverse parity
//
// Returns: 0.0 for even, 1.0 for odd, or NaN for an invalid profile
float contract_field_parity(int mode, uint frame_count, float field_odd)
{
    float profile_first_odd = timing_profile_first_field_odd(mode, 0.0);
    if (!(profile_first_odd == 0.0 || profile_first_odd == 1.0))
        return uintBitsToFloat(0x7fc00000u);
    uint reversed = (field_odd > 0.5) ? 1u : 0u;
    return float((frame_count % 2u + uint(profile_first_odd) + reversed) % 2u);
}

// Returns the current field's storage height in lines.
//
// Parameters:
//   - `mode`: generated timing mode
//   - `source_height`: source frame height
//   - `frame_count`: zero-based frame index
//   - `field_odd`: values greater than one half reverse parity
//
// Returns: the current field's storage height in lines
float contract_frame_height(int mode, float source_height, uint frame_count, float field_odd)
{
    return timing_profile_v_freq(mode, source_height, frame_count, field_odd, 59.94);
}

// Returns the stored clock-domain line width in samples.
//
// Parameters:
//   - `mode`: generated timing mode
//
// Returns: the stored clock-domain line width in samples
float contract_frame_width(int mode)
{
    return timing_profile_clocks_per_line(mode);
}

// Returns the framed-signal sample rate emitted by `frameh.slang`.
//
// Parameters:
//   - `mode`: generated timing mode
//
// Returns: the framed-signal sample rate in Hz

float contract_fs_original(int mode)
{
    return timing_profile_pixel_clock_hz(mode);
}

// Returns the full frame height from a previously computed field height.
//
// Parameters:
//   - `mode`: generated timing mode
//   - `source_height`: source frame height
//   - `field_height`: previously computed field height
//
// Returns: the full frame height in lines
float contract_full_frame_height_for_field(int mode, float source_height, float field_height)
{
    return timing_profile_full_frame_height(mode, source_height, field_height);
}

// Returns the full frame height, including both fields when interlaced.
//
// Parameters:
//   - `mode`: generated timing mode
//   - `source_height`: source frame height
//   - `frame_count`: zero-based frame index
//   - `field_odd`: values greater than one half reverse parity
//
// Returns: the full frame height in lines
float contract_full_frame_height(int mode, float source_height, uint frame_count, float field_odd)
{
    float field_height = timing_profile_v_freq(mode, source_height, frame_count, field_odd, 59.94);
    return timing_profile_full_frame_height(mode, source_height, field_height);
}

// Returns the horizontal line frequency in Hz.
//
// Parameters:
//   - `mode`: generated timing mode
//
// Returns: the horizontal line frequency in Hz
float contract_h_frequency(int mode)
{
    return timing_profile_horizontal_frequency_hz(mode);
}

// Returns 1.0 for interlaced timings and 0.0 otherwise.
//
// Parameters:
//   - `mode`: generated timing mode
//   - `source_height`: source frame height
//
// Returns: 1.0 for interlaced timings and 0.0 otherwise.
float contract_is_interlaced(int mode, float source_height)
{
    float v_mode = timing_profile_v_mode(mode, source_height, 5.0);
    if (!(v_mode == 5.0 || v_mode == 6.0))
        return uintBitsToFloat(0x7fc00000u);
    return v_mode > 5.5 ? 1.0 : 0.0;
}

// Returns the pixel clock in Hz for the selected timing configuration.
//
// Parameters:
//   - `mode`: generated timing mode
//
// Returns: the pixel clock in Hz
float contract_pixel_clock(int mode)
{
    return timing_profile_pixel_clock_hz(mode);
}

// Returns the subcarrier frequency in Hz or 0.0 if the subcarrier is disabled.
// Callers should preserve zero unless a positive frequency is mathematically required.
//
// Parameters:
//   - `mode`: generated timing mode
//
// Returns: the subcarrier frequency in Hz or 0.0 if the subcarrier is disabled.
float contract_subcarrier_freq_hz(int mode)
{
    return timing_profile_subcarrier_hz(mode);
}

#endif  // CONTRACT_TIMING_INC
