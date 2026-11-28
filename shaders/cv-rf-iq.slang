#version 450

// Filename: cv-rf-iq.slang
//
// Copyright (C) 2026 W. M. Martinez
//
// Composite to a real, half-rate RF envelope, with anti-alias filtering.
#pragma name CVRFIQ
#pragma format R16G16_SFLOAT

#define CV_IQ_ANALYSIS
#define CV_RF_IQ_ANALYSIS
#include "cv-iq-common.inc"

#pragma stage vertex
#include "cv-iq-vertex.inc"

#pragma stage fragment
#include "cv-iq-fragment.inc"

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
