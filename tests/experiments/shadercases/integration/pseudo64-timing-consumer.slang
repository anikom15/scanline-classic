#version 450
#include "timing-send-read.inc"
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
    if (!timing_send_valid(Source, vec2(textureSize(Source, 0)))) {
        FragColor = vec4(0.0);
        return;
    }
    vec4 pattern = texelFetch(Source, ivec2(4, 0), 0);
    ivec2 span = ivec2(texelFetch(Source, ivec2(5, 0), 0).xy);
    ivec2 exception = ivec2(texelFetch(Source, ivec2(6, 0), 0).xy);
    ExperimentGeometry geometry = ExperimentGeometry(uint(pattern.x), uint(pattern.y), uint(pattern.z),
        pattern.w, uint(exception.x), exception.y);
    uvec2 width = experiment_geometry_unpack_width(texelFetch(Source, ivec2(8, 0), 0).xyz);
    uint line = uint(abs(vTexCoord.x) * 200.0);
    uint sample_index = uint(abs(vTexCoord.y) * 200.0);
    bool is_uniform = span.x == -1;
    uint start = is_uniform ? experiment_geometry_boundary(width, line, 1u)
                            : experiment_geometry_start(width, geometry, line);
    uvec2 position = is_uniform ? experiment_geometry_uniform_position(width, sample_index)
                               : experiment_geometry_position(width, geometry, sample_index);
    FragColor = vec4(float(start), vec2(position), timing_send_yc_signal(Source).x);
}
