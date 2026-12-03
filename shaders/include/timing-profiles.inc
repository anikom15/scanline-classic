// Filename: timing-profiles.inc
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
// IDE-only declarations; update them when the generator's API changes.
// The build excludes this file and generates the runtime include separately.

#ifndef TIMING_PROFILES_INC
#define TIMING_PROFILES_INC

const ivec2 TIMING_RASTER_EXCEPTIONS[] = ivec2[](ivec2(0));

float timing_profile_resolve_region_525(float region_override);
float timing_profile_resolve_region_625(float region_override);
int timing_profile_select(float profile_id, vec2 size, float fps, float region_525,
                          float region_625, float timing_mode);
void timing_profile_raster_descriptor(int mode, float height, uint frame_count, float field_odd,
                                      out vec4 pattern, out ivec2 exception_span);
float timing_profile_sc_mode(int mode, float legacy, float fps, float region_525, float region_625);
float timing_profile_pixel_mode(int mode, float legacy);
float timing_profile_h_mode(int mode, float legacy);
float timing_profile_h_freq(int mode, float legacy);
float timing_profile_top_blank_lines(int mode, float legacy);
float timing_profile_left_blank_cycles(int mode, float legacy);
float timing_profile_vertical_sync_lines(int mode, float legacy);
float timing_profile_horizontal_sync_cycles(int mode, float legacy);
float timing_profile_field_adjustment(int mode, float legacy);
float timing_profile_first_field_odd(int mode, float legacy);
float timing_profile_initial_phase(int mode, float legacy);
float timing_profile_pal(int mode, float legacy);
float timing_profile_centered_overscan(int mode, float legacy);
float timing_profile_active_left_tracks_line(int mode, float legacy);
double timing_profile_rate_width(int mode, double width, float rate_mhz);
float timing_profile_nominal_width(int mode, float width, float legacy);
float timing_profile_clock_factor(int mode, float width, float legacy);
float timing_profile_active_top(int mode, float source_height, float legacy);
float timing_profile_active_left(int mode, float line_width, float source_width,
                                float clock_factor, float legacy);
float timing_profile_v_mode(int mode, float height, float legacy);
float timing_profile_v_freq(int mode, float height, uint frame_count, float field_odd, float legacy);
float timing_profile_full_frame_height(int mode, float height, float legacy);
dvec4 timing_profile_field_clock_numerators(int mode);
dvec4 timing_profile_field_clock_denominators(int mode);
float timing_profile_pixel_value(int mode, float legacy);
float timing_profile_storage_length(int mode, float height, uint frame_count, float field_odd,
                                    double width, float legacy);
vec2 timing_profile_raster_position(int mode, float height, uint frame_count, float field_odd,
                                    float sample_index, double width);
vec2 timing_profile_line_range(int mode, float height, uint frame_count, float field_odd,
                               float line, double width);
bool timing_profile_presentation_fits(int mode, float height, uint frame_count, float field_odd,
                                      double width, float base_width, float field_height, vec2 texture_size);
dvec2 timing_profile_pixel_ratio(int mode);

#endif  // TIMING_PROFILES_INC
