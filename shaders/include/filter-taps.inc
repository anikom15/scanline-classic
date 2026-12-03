// Filename: filter-taps.inc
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
//
// IDE-only placeholders; update declarations when the generator's API changes.
// The build excludes this file and generates the runtime include separately.

#ifndef FILTER_TAPS_INC
#define FILTER_TAPS_INC

const int SYS_BANDLIMIT_MAX_TAPS = 1;
const int SYS_COMPONENT_MAX_TAPS = 1;
const int SYS_YC_CHROMA_FILTER_MAX_TAPS = 1;
const int SYS_YC_LUMA_FILTER_MAX_TAPS = 1;
const int DISPLAY_COMPOSITE_MAX_TAPS = 1;
const int DISPLAY_COMPONENT_FILTER_MAX_TAPS = 1;
const int DISPLAY_RGB_FILTER_MAX_TAPS = 1;
const int SHARPEN_MAX_TAPS = 1;
const int CV_IQ_MAX_TAPS = 1;
const int IQ_RF_FILTER_MAX_TAPS = 1;
const float CV_IQ_H[] = float[](0.0);

#endif  // FILTER_TAPS_INC
