// Filename: sys-timing.inc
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
// Parameters related to system video output timing

#pragma parameter TIMING_HEADER " —— System: Timing —— " 0.0 0.0 0.0 0.0

#pragma parameter TIMING_PROFILE "System timing profile (see docs)" 0.0 0.0 6.0 1.0
#pragma parameter TIMING_MODE "System timing mode (auto, see docs)" 0.0 0.0 8.0 1.0
#pragma parameter PHASE_ZERO "Initial phase offset (°) " 0.0 0.0 360.0 1.0
#pragma parameter FIELD_ODD "Reverse standard field order (off, on)" 0.0 0.0 1.0 1.0

#pragma parameter BLANKING_COLOR_R "Frame blank color R" 0.0 0.0 1.0 0.01
#pragma parameter BLANKING_COLOR_G "Frame blank color G" 0.0 0.0 1.0 0.01
#pragma parameter BLANKING_COLOR_B "Frame blank color B" 0.0 0.0 1.0 0.01
