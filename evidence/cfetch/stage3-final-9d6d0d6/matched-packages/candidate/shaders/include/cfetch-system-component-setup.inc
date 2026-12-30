// Filename: cfetch-system-component-setup.inc
//
// Copyright (C) 2026 W. M. Martinez
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.

#ifndef CFETCH_SYSTEM_COMPONENT_SETUP_INC
#define CFETCH_SYSTEM_COMPONENT_SETUP_INC

// Exact texture dimensions required by a valid component-filter setup send.
#define CFETCH_SYSTEM_COMPONENT_SETUP_WIDTH 64.0
// Exact height required by a valid component-filter setup send.
#define CFETCH_SYSTEM_COMPONENT_SETUP_HEIGHT 1.0
// Payload version accepted by the component-filter fetch API.
#define CFETCH_SYSTEM_COMPONENT_SETUP_VERSION 2.0

// Returns true for an exact 64 x 1 version-2 component setup texture.
//
// Parameters:
//   - `setup`: component setup texture to validate
//   - `size`: actual component setup texture dimensions
//
// Returns: true for a valid filter setup texture, false otherwise.
bool cfetch_system_component_setup_valid(sampler2D setup, vec2 size)
{
    return size.x == CFETCH_SYSTEM_COMPONENT_SETUP_WIDTH
        && size.y == CFETCH_SYSTEM_COMPONENT_SETUP_HEIGHT
        && texelFetch(setup, ivec2(0, 0), 0).x == CFETCH_SYSTEM_COMPONENT_SETUP_VERSION;
}

// Returns the Y, B-Y and R-Y sample-domain filter designs.
//
// Parameters:
//   - `setup`: validated component setup texture
//
// Returns: Y, B-Y and R-Y sigma in x, y and z, and the tap count in w.
vec4 cfetch_system_component_filter_design(sampler2D setup)
{
    return texelFetch(setup, ivec2(1, 0), 0);
}

// Returns the per-channel component-filter kernel gains.
//
// Parameters:
//   - `setup`: validated component setup texture
//
// Returns: Y, B-Y and R-Y kernel gains in x, y and z.
vec3 cfetch_system_component_filter_gain(sampler2D setup)
{
    return texelFetch(setup, ivec2(2, 0), 0).xyz;
}

// Returns the filter type used to generate the component-filter design.
//
// Parameters:
//   - `setup`: validated component setup texture
//
// Returns: 0 for Gaussian or 1 for Butterworth.
float cfetch_system_component_filter_type(sampler2D setup)
{
    return texelFetch(setup, ivec2(0, 0), 0).y;
}

// Fetch the system component normalization from a validated setup texture.
vec3 cfetch_system_component_filter_normalization(sampler2D setup)
{
    return texelFetch(setup, ivec2(3, 0), 0).xyz;
}

// First coefficient record after the system component setup metadata.
const int CFETCH_SYSTEM_COMPONENT_SETUP_TAP_START = 4;

// Fetch the Y, B-Y and R-Y weights for a tap in convolution order.
vec3 cfetch_system_component_filter_tap(sampler2D setup, int tap)
{
    return texelFetch(setup, ivec2(CFETCH_SYSTEM_COMPONENT_SETUP_TAP_START + tap, 0), 0).xyz;
}

#endif  // CFETCH_SYSTEM_COMPONENT_SETUP_INC
