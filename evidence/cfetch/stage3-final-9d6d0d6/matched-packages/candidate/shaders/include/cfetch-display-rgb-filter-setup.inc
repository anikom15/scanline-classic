// Filename: cfetch-display-rgb-filter-setup.inc
//
// Copyright (C) 2026 W. M. Martinez
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.

#ifndef CFETCH_DISPLAY_RGB_FILTER_SETUP_INC
#define CFETCH_DISPLAY_RGB_FILTER_SETUP_INC

// Exact number of texels required in a valid RGB filter setup row.
#define CFETCH_DISPLAY_RGB_FILTER_SETUP_WIDTH 256.0
// Exact number of rows required in a valid RGB filter setup texture.
#define CFETCH_DISPLAY_RGB_FILTER_SETUP_HEIGHT 1.0
// Version for the SD RGB filter design payload.
#define CFETCH_DISPLAY_RGB_FILTER_SETUP_SD_VERSION 3.0
// Version for the VGA RGB filter design payload.
#define CFETCH_DISPLAY_RGB_FILTER_SETUP_VGA_VERSION 4.0

// Returns whether `setup` has exact dimensions and the version selected by `vga`.
//
// Parameters:
//   - `setup`: RGB filter setup texture to validate
//   - `size`: actual RGB filter setup dimensions
//   - `vga`: true to require the VGA payload version, false for SD
//
// Returns: true only for the exact 256 x 1 texture with the selected version.
bool cfetch_display_rgb_filter_setup_valid(sampler2D setup, vec2 size, bool vga)
{
    float expected_version = vga
        ? CFETCH_DISPLAY_RGB_FILTER_SETUP_VGA_VERSION
        : CFETCH_DISPLAY_RGB_FILTER_SETUP_SD_VERSION;
    return size.x == CFETCH_DISPLAY_RGB_FILTER_SETUP_WIDTH
        && size.y == CFETCH_DISPLAY_RGB_FILTER_SETUP_HEIGHT
        && texelFetch(setup, ivec2(0, 0), 0).x == expected_version;
}

// Returns the normalized cutoff, tap count, Kaiser beta and gain.
//
// Parameters:
//   - `setup`: validated RGB filter setup texture
//
// Returns: normalized cutoff, tap count, beta and gain in that order.
vec4 cfetch_display_rgb_filter_setup_design(sampler2D setup)
{
    return texelFetch(setup, ivec2(1, 0), 0);
}

// Returns the output-to-input sample-width ratio used by the filter design.
//
// Parameters:
//   - `setup`: validated RGB filter setup texture
//
// Returns: the precomputed binary32 sample-width ratio.
float cfetch_display_rgb_filter_setup_delta(sampler2D setup)
{
    return texelFetch(setup, ivec2(2, 0), 0).x;
}

// The first window record follows the header, design and sample-width ratio.
const int CFETCH_DISPLAY_RGB_FILTER_SETUP_TAP_START = 3;

// Fetch the fixed Kaiser window weight for a tap in convolution order.
float cfetch_display_rgb_filter_setup_tap(sampler2D setup, int tap)
{
    return texelFetch(setup, ivec2(CFETCH_DISPLAY_RGB_FILTER_SETUP_TAP_START + tap, 0), 0).x;
}

#endif  // CFETCH_DISPLAY_RGB_FILTER_SETUP_INC
