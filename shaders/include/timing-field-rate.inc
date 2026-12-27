// Filename: timing-field-rate.inc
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

#ifndef TIMING_FIELD_RATE_INC
#define TIMING_FIELD_RATE_INC

uint timing_profile_subframe_field_rate_bits(int mode, uint field_clocks, uint subframes);

#endif  // TIMING_FIELD_RATE_INC
