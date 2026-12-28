// Filename: cfetch-system-yc-filter-setup.inc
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

#ifndef CFETCH_SYSTEM_YC_FILTER_SETUP_INC
#define CFETCH_SYSTEM_YC_FILTER_SETUP_INC

#define CFETCH_SYSTEM_YC_FILTER_SETUP_WIDTH 4.0
#define CFETCH_SYSTEM_YC_FILTER_SETUP_HEIGHT 1.0
#define CFETCH_SYSTEM_YC_FILTER_SETUP_VERSION 1.0

bool cfetch_system_yc_filter_setup_valid(sampler2D setup, vec2 size)
{
    return size.x == CFETCH_SYSTEM_YC_FILTER_SETUP_WIDTH
        && size.y == CFETCH_SYSTEM_YC_FILTER_SETUP_HEIGHT
        && texelFetch(setup, ivec2(0, 0), 0).x == CFETCH_SYSTEM_YC_FILTER_SETUP_VERSION;
}

float cfetch_system_yc_filter_type(sampler2D setup)
{
    return texelFetch(setup, ivec2(0, 0), 0).y;
}

vec4 cfetch_system_yc_luma_filter_design(sampler2D setup)
{
    return texelFetch(setup, ivec2(1, 0), 0);
}

vec4 cfetch_system_yc_chroma_filter_design(sampler2D setup)
{
    return texelFetch(setup, ivec2(2, 0), 0);
}

vec4 cfetch_system_yc_chroma_filter_timing(sampler2D setup)
{
    return texelFetch(setup, ivec2(3, 0), 0);
}

#endif  // CFETCH_SYSTEM_YC_FILTER_SETUP_INC
