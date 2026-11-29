// Filename: display-composite.inc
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

#pragma parameter COMPOSITE_HEADER " —— Service: Composite Input —— " 0.0 0.0 0.0 0.0

#pragma parameter DECODER_SETUP "Setup (auto, off, on)" 0.0 0.0 2.0 1.0
#pragma parameter PAL_DECODER_MODE "PAL Decoder Mode (simple, delay-line, adaptive)" 1.0 0.0 2.0 1.0

#pragma parameter BW_MODE "Monitor mode (off, Y, B-Y, R-Y, Y+B-Y, Y+R-Y, B-Y+R-Y)" 0.0 0.0 6.0 1.0

#pragma parameter COLOR_FILTER_MODE "Filter mode (notch, simple comb, adaptive comb)" 2.0 0.0 2.0 1.0

#pragma parameter DISPLAY_BANDPASS_WIDTH "Chroma bandpass width (MHz)" 1.3 0.3 3.0 0.01
#pragma parameter DISPLAY_BANDPASS_ATTEN_DB "Chroma bandpass attenuation (dB)" 3.0 0.0 20.0 0.1

#pragma parameter COMB_FILTER_LUMA_ADAPT "Comb filter luma correlation factor" 0.7 0.0 1.0 0.01
#pragma parameter COMB_FILTER_2D "Comb filter type (1D, 2D)" 1.0 0.0 1.0 1.0

#pragma parameter DISPLAY_BIAS_Y "Offset Y (IRE)" 0.0 -30.0 30.0 0.1
#pragma parameter DISPLAY_BIAS_C "Offset C (IRE)" 0.0 -30.0 30.0 0.1

#pragma parameter DISPLAY_GAIN_Y "Gain Y (dB)" 0.0 -30.0 30.0 0.1
#pragma parameter DISPLAY_GAIN_C "Gain C (dB)" 0.0 -30.0 30.0 0.1
