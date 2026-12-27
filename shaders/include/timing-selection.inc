// Filename: timing-selection.inc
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

#ifndef TIMING_SELECTION_INC
#define TIMING_SELECTION_INC

float timing_profile_resolve_region_525(float region_override);
float timing_profile_resolve_region_625(float region_override);
int timing_profile_select(float profile_id, vec2 size, float fps, float region_525,
                          float region_625, float timing_mode);

#endif  // TIMING_SELECTION_INC
