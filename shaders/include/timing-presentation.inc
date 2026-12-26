// Filename: timing-presentation.inc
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
#include "fp32x-scaling.inc"

#ifndef TIMING_PRESENTATION_INC
#define TIMING_PRESENTATION_INC

vec2 timing_profile_line_range(int mode, float height, uint frame_count, float field_odd,
                               float line, float width);
bool timing_profile_presentation_fits_maximum(float width, float base_width,
                                              float field_height, vec2 texture_size,
                                              float maximum);
bool timing_profile_presentation_fits(int mode, float height, uint frame_count, float field_odd,
                                      float width, float base_width, float field_height, vec2 texture_size);

#endif  // TIMING_PRESENTATION_INC
