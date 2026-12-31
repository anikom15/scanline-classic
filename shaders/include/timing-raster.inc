// Filename: timing-raster.inc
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

#ifndef TIMING_RASTER_INC
#define TIMING_RASTER_INC

// Returns the raster line pattern for one timing mode and field, and its single line
// exception as (line, clock delta). (0, 0) means no exception; (-1, 0) means uniform
// geometry; (-2, 0) means an invalid descriptor.
void timing_profile_raster_descriptor(int mode, float height, uint frame_count, float field_odd,
                                      out vec4 pattern, out ivec2 exception);

#endif  // TIMING_RASTER_INC
