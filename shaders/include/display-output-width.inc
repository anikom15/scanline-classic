// Filename: display-output-width.inc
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

#ifndef DISPLAY_OUTPUT_WIDTH_INC
#define DISPLAY_OUTPUT_WIDTH_INC

double display_component_output_width(double working_width)
{
    // The fixed 16 MHz output rate is exactly half the 32 MHz working rate.
    return max(1.0lf, working_width * 0.5lf);
}

#endif  // DISPLAY_OUTPUT_WIDTH_INC
