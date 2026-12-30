// Filename: modulation.inc
//
// Copyright (C) 2025 W. M. Martinez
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
// Shared modulation and demodulation functions for composite and S-Video processing

#ifndef MODULATION_INC
#define MODULATION_INC

const float PAL_M_FSC = 3.575611e6;
const float PAL_N_FSC = 3.58205625e6;
const vec3 PAL_M_FSC_PARTS = vec3(3.0, 575611.0, 0.0);
const vec3 PAL_N_FSC_PARTS = vec3(3.0, 582056.0, 25000.0);

// Phase normalization helper. Keeps phase bounded in [-PI, PI].
// Prefer calling this at the call site right before trig for best optimizer behavior.
float normalize_phase(float phase) {
    return mod(phase + PI, 2.0 * PI) - PI;
}

#endif  // MODULATION_INC

