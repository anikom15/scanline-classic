// Filename: timing-properties.inc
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
//
// IDE-only declarations; the build generates the runtime include.

#include "timing-line-standard.inc"

#ifndef TIMING_PROPERTIES_INC
#define TIMING_PROPERTIES_INC

float timing_profile_subcarrier_hz(int mode);
float timing_profile_pixel_clock_hz(int mode);
float timing_profile_clocks_per_line(int mode);
float timing_profile_horizontal_frequency_hz(int mode);
float timing_profile_top_blank_lines(int mode, float unprofiled_value);
float timing_profile_left_blank_cycles(int mode, float unprofiled_value);
float timing_profile_vertical_sync_lines(int mode, float unprofiled_value);
float timing_profile_horizontal_sync_cycles(int mode, float unprofiled_value);
float timing_profile_horizontal_clamp_porch_end(int mode, float unprofiled_value);
float timing_profile_first_field_odd(int mode, float unprofiled_value);
float timing_profile_initial_phase(int mode, float unprofiled_value);
float timing_profile_pal(int mode, float unprofiled_value);
float timing_profile_centered_overscan(int mode, float unprofiled_value);
float timing_profile_active_left_tracks_line(int mode, float unprofiled_value);
float timing_profile_nominal_width(int mode, float width, float unprofiled_value);
float timing_profile_clock_factor(int mode, float width);
// Returns the square-pixel reference clock of one progressive field.
//
// Parameters:
//   - `mode`: generated timing mode
//
// Returns: the clock declared by the profile; otherwise 135/22 MHz for 525-line
//   modes, 7.375 MHz for 625-line modes and 0.0 for mode zero and modes without
//   fixed horizontal divisors. NaN for an invalid mode.
float timing_profile_reference_clock_hz(int mode);
float timing_profile_active_top(int mode, float source_height, float unprofiled_value);
float timing_profile_active_left(int mode, float line_width, float source_width,
                                 float clock_factor, float unprofiled_value);
float timing_profile_v_mode(int mode, float height, float unprofiled_value);
float timing_profile_v_freq(int mode, float height, uint frame_count, float field_odd, float unprofiled_value);
float timing_profile_full_frame_height(int mode, float height, float unprofiled_value);
uvec4 timing_profile_field_clock_numerators(int mode);
uvec4 timing_profile_field_clock_denominators(int mode);

#endif  // TIMING_PROPERTIES_INC
