// Filename: timing-raster-position.inc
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
// IDE-only declaration; the build generates the runtime include.
#ifndef TIMING_RASTER_POSITION_INC
#define TIMING_RASTER_POSITION_INC

vec2 timing_profile_raster_position(int mode, float height, uint frame_count, float field_odd,
                                    float sample_index, double width);

#endif  // TIMING_RASTER_POSITION_INC
