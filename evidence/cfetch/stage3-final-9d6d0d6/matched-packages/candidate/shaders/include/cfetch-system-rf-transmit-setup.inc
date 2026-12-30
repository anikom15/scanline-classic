// Filename: cfetch-system-rf-transmit-setup.inc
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

#ifndef CFETCH_SYSTEM_RF_TRANSMIT_SETUP_INC
#define CFETCH_SYSTEM_RF_TRANSMIT_SETUP_INC

// Dimensions and version of the transmitter filter setup payload.
#define CFETCH_SYSTEM_RF_TRANSMIT_SETUP_WIDTH 4.0
#define CFETCH_SYSTEM_RF_TRANSMIT_SETUP_HEIGHT 1.0
#define CFETCH_SYSTEM_RF_TRANSMIT_SETUP_VERSION 1.0

// Returns the version and whole-sample advance, or zero for a wrong size.
// A zero version also identifies invalid producer inputs.
vec2 cfetch_system_rf_transmit_header(sampler2D setup, vec2 size)
{
    if (size.x != CFETCH_SYSTEM_RF_TRANSMIT_SETUP_WIDTH
        || size.y != CFETCH_SYSTEM_RF_TRANSMIT_SETUP_HEIGHT)
        return vec2(0.0);
    return texelFetch(setup, ivec2(0, 0), 0).xy;
}

// Returns the filter design from a validated transmitter setup.
vec4 cfetch_system_rf_transmit_design(sampler2D setup)
{
    return texelFetch(setup, ivec2(1, 0), 0);
}

// Returns the first four Chebyshev interpolation weights from a validated setup.
vec4 cfetch_system_rf_transmit_weights_low(sampler2D setup)
{
    return texelFetch(setup, ivec2(2, 0), 0);
}

// Returns the last four Chebyshev interpolation weights from a validated setup.
vec4 cfetch_system_rf_transmit_weights_high(sampler2D setup)
{
    return texelFetch(setup, ivec2(3, 0), 0);
}

#endif  // CFETCH_SYSTEM_RF_TRANSMIT_SETUP_INC
