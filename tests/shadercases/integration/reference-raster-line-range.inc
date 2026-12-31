// Test-only binary64 reference for raster line boundaries.
vec2 reference_raster_line_range(
    vec4 pattern, ivec2 exception_span, float line, double width)
{
    if (exception_span.x == -1) {
        float start = float(ceil(double(line) * width));
        float end = float(ceil(double(line + 1.0) * width));
        return vec2(start, end - start);
    }
    if (exception_span.x < 0)
        return vec2(uintBitsToFloat(0x7fc00000u));
    float clock_start = raster_clock_start(line, pattern, exception_span);
    float clock_end = raster_clock_start(line + 1.0, pattern, exception_span);
    float start = float(ceil(double(clock_start) * width / double(pattern.z)));
    float end = float(ceil(double(clock_end) * width / double(pattern.z)));
    return vec2(start, end - start);
}
