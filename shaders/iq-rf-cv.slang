#version 450

// Filename: iq-rf-cv.slang
//
// Copyright (C) 2026 W. M. Martinez
//
// Coherent demodulation and halfband interpolation of the RF envelope.
#pragma name IQRFCV
#pragma format R16_SFLOAT

#define IQ_RF_CV_SYNTHESIS
#include "cv-iq-common.inc"

#pragma stage vertex
#include "cv-iq-vertex.inc"

#pragma stage fragment
#include "cv-iq-fragment.inc"

void main()
{
    vec2 pixel = floor(vTexCoord * config.OutputSize.xy);
    float index = pixel.y * CVWidth + pixel.x;
    if (TextureFits < 0.5) {
        FragColor = vec4(1.0, 0.0, 1.0, 1.0);
        return;
    }
    if (pixel.x >= CVWidth || index >= CVLength) {
        FragColor = vec4(0.0);
        return;
    }
    float value = 0.0;
    if (mod(index, 2.0) < 0.5) {
        value = fetch_input_sample(Source, config.SourceSize.xy, index * 0.5, IQWidth, IQLength - 1.0).r;
    } else {
        for (int k = 0; k < CV_IQ_MAX_TAPS; ++k) {
            float offset = float(2 * k - (CV_IQ_MAX_TAPS - 1));
            value += rf_iq_interpolation_tap(k) * fetch_input_sample(Source, config.SourceSize.xy,
                (index - offset) * 0.5, IQWidth, IQLength - 1.0).r;
        }
        value /= InterpGain;
    }
    FragColor = vec4(value, 0.0, 0.0, 1.0);
}
