// Filename: timing-carrier-data.inc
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

#ifndef TIMING_CARRIER_DATA_INC
#define TIMING_CARRIER_DATA_INC

const uint TIMING_PIXEL_RATIO_RELATIVE = 0u;
const uint TIMING_PIXEL_RATIO_FIXED = 1u;
const uint TIMING_PIXEL_RATIO_LEGACY = 2u;
const uint TIMING_PIXEL_RATIO_INVALID = 3u;

bool timing_profile_subcarrier_ticks_parts(int mode, out uvec2 ticks);
uvec4 timing_profile_pixel_ratio_components(int mode);

#endif  // TIMING_CARRIER_DATA_INC
