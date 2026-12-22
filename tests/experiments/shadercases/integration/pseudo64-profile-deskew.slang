#version 450
#include "pseudo64-deskew.inc"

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
    width = width.y < 0x40000000u ? experiment_width_one() : uvec2(width.x, width.y - 0x00100000u);
    uint line = uint(abs(input_value.z) * (geometry.lines - 1.0));
    uint clocks = experiment_geometry_clock_start(line, geometry);
    uint stored = experiment_geometry_boundary(width, clocks, geometry.nominal);
    uvec2 physical;
    uint offset;
    bool valid = experiment_deskew(width, clocks, geometry.nominal, stored, physical, offset);
    FragColor = valid ? vec4(uintBitsToFloat(offset), parts.xy, float(stored) * 1.0e-20) : vec4(0.0);
}
