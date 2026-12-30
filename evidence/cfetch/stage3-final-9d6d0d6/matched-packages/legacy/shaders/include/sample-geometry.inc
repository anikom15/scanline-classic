// Filename: sample-geometry.inc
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

#include "timing-properties.inc"
#include "timing-sample-data.inc"

#ifndef SAMPLE_GEOMETRY_INC
#define SAMPLE_GEOMETRY_INC

// Computes the adjusted scalar width and its effective sample rate.
//
// Parameters:
//   - `mode`: generated timing mode; zero selects the legacy profile
//   - `working_mhz`: requested sample rate in MHz
//
// Returns: width and effective Hz; invalid modes or finite-rate intermediate
//   overflow return NaNs
vec2 sample_geometry(int mode, float working_mhz)
{
    float clock = timing_profile_pixel_clock_hz(mode);
    if (!(clock > 0.0))
        return vec2(uintBitsToFloat(0x7fc00000u));
    float nominal = timing_profile_clocks_per_line(mode);
    if (!(working_mhz > 0.0))
        return vec2(nominal, clock);
    if (working_mhz == 32.0)
        return timing_profile_sd_sample_geometry(mode).xy;
    if (working_mhz == 16.0)
        return timing_profile_sd_sample_geometry(mode).zw;
    precise float requested_hz = working_mhz * 1.0e6;
    precise float product = nominal * requested_hz;
    if (isinf(product) && !isinf(requested_hz))
        return vec2(uintBitsToFloat(0x7fc00000u));
    precise float width = product / clock;
    if (width < 1.0)
        return vec2(1.0, requested_hz);
    precise float ratio = width / nominal;
    precise float effective_hz = ratio * clock;
    return vec2(width, effective_hz);
}

#endif  // SAMPLE_GEOMETRY_INC
