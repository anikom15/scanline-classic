#version 450

// Filename: sys-cv-rf-iq.slang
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
// Composite to a real, half-rate RF envelope, with anti-alias filtering.
#pragma name SysCvRfIq
#pragma format R16G16_SFLOAT

#define CV_IQ_ANALYSIS
#define CV_RF_IQ_ANALYSIS
#include "include/rf-common.inc"

#pragma stage vertex
#include "rf-vertex.inc"

#pragma stage fragment
#include "include/rf-fragment.inc"

void main()
{
    vec2 pixel = floor(vTexCoord * config.OutputSize.xy);
    float index = pixel.y * IQWidth + pixel.x;
    if (TextureFits < 0.5) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    if (pixel.x >= IQWidth || index >= IQLength) {
        FragColor = vec4(0.0);
        return;
    }
    float center = 2.0 * index;
    float even = fetch_input_sample(Source, config.SourceSize.xy, center, CVWidth, CVLength - 1.0).r;
    float odd = 0.0;
    for (int k = 0; k < CV_IQ_MAX_TAPS; ++k) {
        float offset = float(2 * k - (CV_IQ_MAX_TAPS - 1));
        odd += rf_iq_interpolation_tap(k) * fetch_input_sample(
            Source, config.SourceSize.xy, center - offset, CVWidth, CVLength - 1.0).r;
    }
    FragColor = vec4(0.5 * (even + odd / InterpGain), 0.0, 0.0, 1.0);
}
