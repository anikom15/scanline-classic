#version 450
#extension GL_GOOGLE_include_directive : require
#include "timing-test-profiles.inc"
#include "clamp-render.inc"

layout(set = 0, binding = 1) uniform sampler2D Source;
layout(location = 0) out vec4 result;

void main()
{
    uint record = uint(gl_FragCoord.x);
    ClampState state;
    state.width = 4.0;
    state.base_width = 4.0;
    state.data_length = 8.0;
    state.packed_width = 8.0;
    state.active_left_tracks_line = 0.0;
    state.active_left = 4.0;
    state.active_top = 0.0;
    state.active_height = 2.0;
    state.horizontal_sync = 0.0;
    state.vertical_sync = 0.0;
    state.horizontal_porch_end = 4.0;
    state.maximum_porch_clocks = 4.0;
    state.guard_clocks = 0.0;
    state.texture_fits = 1.0;
    state.valid = 1.0;
    state.horizontal_phase = ivec2(1, 0);
    state.pattern = vec4(4.0, 4.0, 4.0, 2.0);
    state.exceptions = ivec2(-1, 0);
    float index = float(min(record / 2u, 4u));
    result = clamp_sample_components(Source, vec2(textureSize(Source, 0)),
        vec2(index, 0.0), state, 1, vec2(4.0, 2.0), 0u,
        false, vec4(1.0), 2.0, record % 2u == 0u);
}
