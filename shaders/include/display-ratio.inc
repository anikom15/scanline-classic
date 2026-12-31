// Filename: display-ratio.inc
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

#ifndef DISPLAY_RATIO_INC
#define DISPLAY_RATIO_INC

// Reduces a working-to-output sample rate ratio to one of the allowed ratios 1, 4/3, 3/2 and 2.
// The quotient of the two rates must match the ratio within a relative 1e-5. That tolerance
// absorbs the rounding of effective rates, such as catalog SD output rates, which are not stored
// as exact nominal values; the allowed ratios differ by at least 1/12, so no two can match.
//
// Parameters:
//   - `working_hz`: working sample rate in hertz, finite and positive
//   - `output_hz`: output sample rate in hertz, finite and positive
//   - `ratio_num`, `ratio_den`: receive the reduced ratio `working / output`; both are 0 on failure
//
// Returns: true when the rates give an allowed ratio
bool display_ratio_from_rates(float working_hz, float output_hz, out int ratio_num, out int ratio_den)
{
    ratio_num = 0;
    ratio_den = 0;
    if (!(working_hz > 0.0 && output_hz > 0.0 && !isinf(working_hz) && !isinf(output_hz)))
        return false;
    float quotient = working_hz / output_hz;
    if (abs(quotient - 1.0) <= 1.0e-5) {
        ratio_num = 1;
        ratio_den = 1;
    } else if (abs(quotient - 4.0 / 3.0) <= 4.0e-5 / 3.0) {
        ratio_num = 4;
        ratio_den = 3;
    } else if (abs(quotient - 1.5) <= 1.5e-5) {
        ratio_num = 3;
        ratio_den = 2;
    } else if (abs(quotient - 2.0) <= 2.0e-5) {
        ratio_num = 2;
        ratio_den = 1;
    }
    return ratio_num != 0;
}

#endif  // DISPLAY_RATIO_INC
