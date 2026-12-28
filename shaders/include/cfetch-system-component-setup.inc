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
#define CFETCH_SYSTEM_COMPONENT_SETUP_WIDTH 3.0
#define CFETCH_SYSTEM_COMPONENT_SETUP_HEIGHT 1.0
#define CFETCH_SYSTEM_COMPONENT_SETUP_VERSION 1.0

// Returns true for an exact 3 x 1 version-1 component setup texture.
//
// Parameters:
//   - `setup`: component setup texture
//   - `size`: actual component setup texture dimensions
bool cfetch_system_component_setup_valid(sampler2D setup, vec2 size)
{
    return size.x == CFETCH_SYSTEM_COMPONENT_SETUP_WIDTH
        && size.y == CFETCH_SYSTEM_COMPONENT_SETUP_HEIGHT
        && texelFetch(setup, ivec2(0, 0), 0).x == CFETCH_SYSTEM_COMPONENT_SETUP_VERSION;
}

// Returns Y, B-Y, R-Y sample-domain sigma and the tap count.
//
// Parameters:
//   - `setup`: validated component setup texture
vec4 cfetch_system_component_filter_design(sampler2D setup)
{
    return texelFetch(setup, ivec2(1, 0), 0);
}

// Returns per-channel kernel gains in RGB order.
//
// Parameters:
//   - `setup`: validated component setup texture
vec3 cfetch_system_component_filter_gain(sampler2D setup)
{
    return texelFetch(setup, ivec2(2, 0), 0).xyz;
}

// Returns 0 for Gaussian or 1 for Butterworth.
//
// Parameters:
//   - `setup`: validated component setup texture
float cfetch_system_component_filter_type(sampler2D setup)
{
    return texelFetch(setup, ivec2(0, 0), 0).y;
}

#endif  // CFETCH_SYSTEM_COMPONENT_SETUP_INC
