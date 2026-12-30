// Filename: timing-line-standard.inc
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

#ifndef TIMING_LINE_STANDARD_INC
#define TIMING_LINE_STANDARD_INC

// Returns the line standard of a timing mode.
//
// Parameters:
//   - `mode`: generated timing mode
//
// Returns: 525.0 or 625.0 as declared by the profile, 525.0 for mode zero, or
//   NaN for an invalid mode.
float timing_profile_line_standard(int mode);

#endif  // TIMING_LINE_STANDARD_INC
