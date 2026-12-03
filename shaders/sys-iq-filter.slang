#version 450

// Filename: sys-iq-filter.slang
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

#pragma name SysIqFilter
#pragma format R16G16_SFLOAT

#define IQ_TX_STAGE
#include "include/rf-filter-common.inc"

#pragma stage vertex
#include "rf-vertex.inc"

#pragma stage fragment
#include "rf-filter-fragment.inc"
