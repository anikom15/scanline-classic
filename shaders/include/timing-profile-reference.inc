// Filename: timing-profile-reference.inc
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
// IDE-only declarations for test and P64 reference helpers; not a runtime include.

#ifndef TIMING_PROFILE_REFERENCE_INC
#define TIMING_PROFILE_REFERENCE_INC

uvec2 timing_profile_pixel_clock_exact_bits(int mode);
bool timing_profile_storage_factors_bits(int mode, float height, uint frame_count,
                                         float field_odd, out uvec2 clocks,
                                         out uvec2 scale);

#endif  // TIMING_PROFILE_REFERENCE_INC
