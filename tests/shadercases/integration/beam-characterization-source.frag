#version 450

// Synthetic packed frame for beam characterization captures: a 1024 x 512 gradient with bright
// blocks, so bloom and bicubic taps see structure at every mip level. The harness runs this at the
// fixed size 1024 x 512 and uses the pixel centers directly.
layout(location = 0) out vec4 color;

void main()
{
    vec2 p = gl_FragCoord.xy;
    vec2 uv = p / vec2(1024.0, 512.0);
    float block = (mod(floor(p.x), 37.0) < 4.0 && mod(floor(p.y), 29.0) < 3.0) ? 1.0 : 0.0;
    vec3 base = vec3(uv.x, uv.y, 0.5 * (uv.x + uv.y));
    color = vec4(base + block * vec3(6.0, 3.0, 1.0), 0.25 + 0.5 * uv.x);
}
