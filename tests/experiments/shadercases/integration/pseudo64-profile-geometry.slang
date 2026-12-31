#version 450

#include "pseudo64-profile-raster.inc"

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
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
layout(set = 0, binding = 2) uniform sampler2D Source;

void main()
{
    vec4 input_value = texture(Source, vTexCoord);
    int mode = 1 + int(abs(input_value.x) * 10.0);
    ExperimentGeometry geometry;
    if (!experiment_geometry_profile(mode, 240.0 + abs(input_value.y) * 300.0,
                                     uint(abs(input_value.z) * 10.0), input_value.w, geometry)) {
        FragColor = vec4(0.0);
        return;
    }
    uvec2 clock;
    vec3 parts;
    uvec2 width = experiment_profile_width(mode, 13.5 + abs(input_value.y) * 40.0,
                                          0.0, false, clock, parts);
    width = experiment_geometry_unpack_width(parts);
    uint line = uint(abs(input_value.z) * (geometry.lines - 1.0));
    uint start = experiment_geometry_start(width, geometry, line);
    uvec2 position = experiment_geometry_position(width, geometry, start);
    FragColor = vec4(parts, float(position.x + position.y + start + clock.x) * 1.0e-20);
}
