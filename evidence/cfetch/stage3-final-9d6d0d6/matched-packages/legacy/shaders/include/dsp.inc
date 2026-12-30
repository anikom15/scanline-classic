// Filename: dsp.inc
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
// Functions for 1D analog-modeled DSP

#ifndef DSP_INC
#define DSP_INC

const float DSP_SD_WORKING_FS = 32.0e6;
const float DSP_SD_OUTPUT_FS = 16.0e6;

#define DSP_SD_IQ_WORKING_FS (DSP_SD_WORKING_FS / 2.0)
#define DSP_SD_IQ_OUTPUT_FS DSP_SD_WORKING_FS

struct DSPStorage {
    ivec2 size;
    int packed_width;
    int data_length;
};

// Returns the 1D index of the sample at the given 2D coordinates in the packed storage
//
// Parameters:
//   - `storage`: storage descriptor containing size, packed width, and data length
//   - `coord`: the 2D coordinates of the sample in the packed grid
//   - `offset`: an additional offset to apply to the computed 1D index
//
// Returns: the 1D index corresponding to the given 2D coordinates and offset
//
// `index` is guaranteed to be within the valid range [0, storage.data_length - 1]
int get_input_index(DSPStorage storage, ivec2 coord, int offset)
{
    return clamp(coord.y * storage.packed_width + coord.x + offset, 0, storage.data_length - 1);
}

// Samples a packed 2D grid of stored samples as a 1D stream
//
// Parameters:
//   - `source`: the input texture containing the packed sample grid
//   - `storage`: storage descriptor containing size, packed width, and data length
//   - `x`: the 0-based index of the sample to fetch in the 1D stream
//
// Returns: the RGBA sample value at the requested index
//
// Use `get_input_index` to compute the 1D index from 2D coordinates before fetching samples
vec4 fetch_input_sample_new(sampler2D source, DSPStorage storage, int x)
{
    ivec2 texel;

    texel.y = x / storage.packed_width;
    texel.x = x - texel.y * storage.packed_width;

    return texelFetch(source, texel, 0);
}

// Samples a packed 2D grid of stored samples as a 1D stream
//
// Parameters:
//   - `source`: the input texture containing the packed sample grid
//   - `source_size`: the dimensions of the input texture in pixels
//   - `sample_index`: the 0-based index of the sample to fetch in the 1D stream
//   - `frame_width`: the storage stride in samples, not the raster line width
//   - `input_data_limit`: the inclusive index of the last valid sample;
//     out-of-range indices are clamped with repeat-edge behavior
//
// Returns: the RGBA sample value at the requested index
vec4 fetch_input_sample(sampler2D source, vec2 source_size, float sample_index, float frame_width, float input_data_limit)
{
    int frame_width_i = max(int(frame_width + 0.5), 1);
    int input_data_limit_i = max(int(input_data_limit + 0.5), 0);
    int clamped_index_i = clamp(int(floor(clamp(sample_index, 0.0, input_data_limit))),
        0, input_data_limit_i);
    int texel_y = clamped_index_i / frame_width_i;
    int texel_x = clamped_index_i - texel_y * frame_width_i;

    texel_x = clamp(texel_x, 0, max(int(source_size.x) - 1, 0));
    texel_y = clamp(texel_y, 0, max(int(source_size.y) - 1, 0));

    return texelFetch(source, ivec2(texel_x, texel_y), 0);
}

// Stop at the first span covering the field, 20 levels, or the quality limit.
int dyadic_max_lod(int data_length, int sample_count)
{
    int remaining = max(data_length, 1);
    int lod = 0;
    while (remaining > 1 && lod < 20) {
        remaining = remaining / 2 + remaining % 2;
        lod += 1;
    }
    return min(lod, sample_count - 1);
}

// Reconstructs the absolute wrapped carrier phase at a given sample index
// Parameters:
//   - `sample_index`: the 0-based index of the sample in the 1D stream
//   - `f`: the carrier frequency in Hz
//   - `Fs`: the sampling frequency in Hz
//   - `phi`: the initial normalized carrier phase at sample index 0
//
// Returns: the normalized carrier phase wrapped to [0, 1)
float carrier_phase(float sample_index, float f, float Fs, float phi)
{
    float fn = fract(f / max(Fs, EPS));
    float N = 1.0 / max(fn, EPS);

    return fract((sample_index - N * floor(sample_index / N)) * fn + (phi == 1.0 ? 0.0 : phi));
}

#endif  // DSP_INC
