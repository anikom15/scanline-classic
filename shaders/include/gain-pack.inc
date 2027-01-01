// Filename: gain-pack.inc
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

#ifndef GAIN_PACK_INC
#define GAIN_PACK_INC

// Average and peak make-up gain travel together in the alpha of R16G16B16A16_SFLOAT passes. A
// half float holds only 11 significant bits, so the pair is not stored as a number: its 14-bit
// code is written into the exponent and fraction bits, which every code survives exactly.

// Float bits of 2^-14, the smallest normal half, shifted down to the half fraction boundary.
const uint GAIN_PAIR_BASE = 113u << 10;

// Packs gains in [0, 1] as 8 bits of average and 6 bits of peak.
float pack_gain_pair(float avg_gain, float peak_gain)
{
    uint avg8 = uint(floor(clamp(avg_gain, 0.0, 1.0) * 255.0 + 0.5));
    uint peak6 = uint(floor(clamp(peak_gain, 0.0, 1.0) * 63.0 + 0.5));
    return uintBitsToFloat((GAIN_PAIR_BASE + (avg8 << 6) + peak6) << 13);
}

// Reverses pack_gain_pair().
void unpack_gain_pair(float packed, out float avg_gain, out float peak_gain)
{
    uint code = (floatBitsToUint(packed) >> 13) - GAIN_PAIR_BASE;
    avg_gain = float(code >> 6) / 255.0;
    peak_gain = float(code & 63u) / 63.0;
}

#endif  // GAIN_PACK_INC
