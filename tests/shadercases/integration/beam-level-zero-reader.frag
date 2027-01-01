#version 450
#extension GL_GOOGLE_include_directive : require
#define ENABLE_MIPMAPPING
#define OPTION_DEBUG
#include "display-beam.inc"

layout(set = 0, binding = 0, std430) readonly buffer Request {
    float filter_type;
} request;
layout(set = 0, binding = 1) uniform sampler2D Source;
layout(location = 0) out vec4 color;

// Renders a 64 x 64 frame into 11 columns, so neighbouring pixels are several texels apart and
// implicit derivatives would select the marker level.
void main()
{
    BeamGeometry g = beam_geometry(0.0, 0.0, 50.0, 50.0, 50.0, 50.0, 0.0, 0.0,
        0.0, 0.0, 0.0, 0.0, false);
    BeamFrame frame = BeamFrame(4.0 / 3.0, 64.0, 64.0, vec2(1.0), 64.0, vec2(0.0));
    BeamSurface surface = display_beam_surface(64.0, 64.0, vec2(64.0));
    color = beam_render(Source, vec4(64.0, 64.0, 1.0 / 64.0, 1.0 / 64.0), frame, surface, g,
        beam_kernel(50.0), 0.0, request.filter_type, gl_FragCoord.xy / 11.0, 1.0 / 11.0);
}
