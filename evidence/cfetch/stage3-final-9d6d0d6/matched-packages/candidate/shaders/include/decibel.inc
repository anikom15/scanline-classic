// Filename: decibel.inc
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

#ifndef DECIBEL_INC
#define DECIBEL_INC

const float DECIBEL_LN10 = 2.30258509299;
const float DECIBEL_EPS = 1.19209289551e-7;

// dB is in dB; the result is a linear amplitude ratio (10^(dB/20)).
float db_to_linear(float db)
{
    return exp(db * (DECIBEL_LN10 / 20.0));
}

// linear is a nonnegative amplitude ratio. Values below DECIBEL_EPS are floored
// before taking log, so zero/negative inputs produce a finite lower-bound result.
float linear_to_db(float linear)
{
    return 20.0 * log(max(linear, DECIBEL_EPS)) / DECIBEL_LN10;
}

// dB is in dB; the result is a linear power ratio (10^(dB/10)).
float db_to_linear_power(float db)
{
    return exp(db * (DECIBEL_LN10 / 10.0));
}

// power is nonnegative power. Values below DECIBEL_EPS are floored before log.
float power_to_db(float power)
{
    return 10.0 * log(max(power, DECIBEL_EPS)) / DECIBEL_LN10;
}

// Voltage to decibels conversion. Assumes voltage is a nonnegative amplitude ratio.
float voltage_to_db(float voltage)
{
    return 20.0 * log(max(voltage, DECIBEL_EPS)) / DECIBEL_LN10;
}

#endif  // DECIBEL_INC
