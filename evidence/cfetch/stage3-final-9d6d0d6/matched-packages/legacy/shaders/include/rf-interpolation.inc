// Filename: rf-interpolation.inc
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

#include "common.inc"
#include "filter-taps.inc"

#ifndef RF_INTERPOLATION_INC
#define RF_INTERPOLATION_INC

float rf_iq_interpolation_tap(int k)
{
    float offset = float(2 * k - (CV_IQ_MAX_TAPS - 1));
    return CV_IQ_H[k] * sin(0.5 * PI * offset);
}

float rf_iq_interpolation_gain()
{
    float gain = 0.0;
    for (int k = 0; k < CV_IQ_MAX_TAPS; ++k)
        gain += rf_iq_interpolation_tap(k);
    return gain;
}

#endif  // RF_INTERPOLATION_INC
