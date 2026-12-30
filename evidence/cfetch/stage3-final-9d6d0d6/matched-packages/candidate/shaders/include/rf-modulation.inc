// Filename: rf-modulation.inc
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

#ifndef RF_MODULATION_INC
#define RF_MODULATION_INC

float rf_cv_modulation_amplitude(float cv)
{
    return 1.0 - 0.9 * cv;
}

float rf_cv_demodulate_amplitude(float amplitude)
{
    return (1.0 - amplitude) / 0.9;
}

#endif  // RF_MODULATION_INC
