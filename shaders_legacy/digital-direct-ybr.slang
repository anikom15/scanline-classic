#version 450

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
// Convert the DAC's component output to unscaled YBR before analog modulation.
// The older composite/S-Video DAC modes already supply carrier components.

#pragma name DigitalDirectYBR
#pragma format R16G16B16A16_SFLOAT

#include "color.inc"
#include "menus/parameters/digital-ycbcr.inc"

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
    float VIDEO_MODE;
    float YCBCR_MODEL;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 1) uniform sampler2D Source;

vec3 digital_direct_to_ybr(vec3 signal, float video_mode, float model)
{
    if (video_mode <= 1.5)
        return yuv_to_ybr(signal);
    if (!(model >= 0.0 && model <= 2.0)) {
        float invalid = uintBitsToFloat(0x7fc00000u);
        return vec3(invalid);
    }
    float kr = model < 0.5 ? 0.299 : 0.2126;
    float kb = model < 0.5 ? 0.114 : 0.0722;
    return vec3(signal.r, signal.g * (2.0 * (1.0 - kb)),
                signal.b * (2.0 * (1.0 - kr)));
}

void main()
{
    vec4 input_signal = texture(Source, vTexCoord);
    vec3 ybr = digital_direct_to_ybr(input_signal.rgb, global.VIDEO_MODE, global.YCBCR_MODEL);
    if (isnan(ybr.r)) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    FragColor = vec4(ybr, input_signal.a);
}
