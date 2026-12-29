// Filename: mvp-ubo.inc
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

// Deprecated compatibility layout for RetroArch stable D3D12.
#ifndef MVP_UBO_INC
#define MVP_UBO_INC

#ifndef OPTION_UBO_NONCOMPATIBLE
layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;
#endif

#endif  // MVP_UBO_INC
