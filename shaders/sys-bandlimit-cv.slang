#version 450

// Filename: sys-bandlimit-cv.slang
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

#pragma name SysCVBandlimit
#pragma format R16_SFLOAT

#define SYS_BANDLIMIT_CV
#pragma include_optional "../config/options.cfg"
#pragma parameter DEBUG_SYS_CV_BANDLIMIT_HEADER " —— Debug Sys CV Bandlimit —— " 0.0 0.0 0.0 0.0
#pragma parameter SYS_CV_BANDLIMIT_BYPASS "System CV bandlimit bypass" 0.0 0.0 1.0 1.0
#ifdef OPTION_DEBUG
#endif

#include "sys-bandlimit.inc"
