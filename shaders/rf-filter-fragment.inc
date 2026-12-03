// Filename: rf-filter-fragment.inc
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
    float fs_mhz = DSP_SD_IQ_WORKING_FS / 1.0e6;
    vec2 rf_upper_parameters = iq_rf_upper_parameters(config.OriginalFPS);
    float upper = rf_upper_parameters.x / fs_mhz;
    float vestige = global.IQ_RF_VESTIGE_BANDWIDTH / fs_mhz;
    int radius = int((max(RFDesign.x, RFDesign.y) - 1.0) * 0.5);
    bool vsb = RFDesign.w > 0.5;
    float tracking = iq_rf_tracking(vsb, global.IQ_RF_TRACKING);
    vec2 filtered = vec2(0.0);
    for (int k = 0; k < IQ_RF_FILTER_MAX_TAPS; ++k) {
        int offset = k - radius;
        if (offset > radius)
            break;
        vec2 tap = iq_rf_kernel(float(offset), upper, vestige, RFDesign.x, RFDesign.y,
                                vsb, tracking);
        vec2 signal = fetch_input_sample(Source, config.SourceSize.xy, index - float(offset),
                                        IQWidth, IQLength - 1.0).rg;
        filtered += vec2(tap.x * signal.x - tap.y * signal.y,
                         tap.x * signal.y + tap.y * signal.x);
    }
    FragColor = vec4(filtered / RFDesign.z, 0.0, 1.0);
}
