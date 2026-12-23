// Test-only independent FP64 reference for inverse raster position.

#ifndef REFERENCE_RASTER_POSITION_INC
#define REFERENCE_RASTER_POSITION_INC

vec2 reference_raster_position(vec4 pattern, ivec2 exception_span, float sample_index, double width)
{
    if (exception_span.x == -1) {
        float line = float(floor(double(sample_index) / width));
        float start = float(ceil(double(line) * width));
        return vec2(sample_index - start, line);
    }
    if (exception_span.x < 0)
        return vec2(uintBitsToFloat(0x7fc00000u));

    if (exception_span.y == 0 && pattern.x == pattern.z && pattern.y == pattern.z) {
        float line = float(floor(double(sample_index) / width));
        float start = float(ceil(double(raster_clock_start(line, pattern, exception_span)) * width / double(pattern.z)));
        return vec2(sample_index - start, line);
    }

    if (exception_span.y <= 1) {
        double clock = floor(double(sample_index) * double(pattern.z) / width);
        float line;
        if (exception_span.y == 1) {
            ivec2 exception = TIMING_RASTER_EXCEPTIONS[exception_span.x];
            float exception_line = float(exception.x - 1);
            float start_clock = raster_clock_start(exception_line, pattern, exception_span);
            float end_clock = raster_clock_start(exception_line + 1.0, pattern, exception_span);
            double start = ceil(double(start_clock) * width / double(pattern.z));
            double end = ceil(double(end_clock) * width / double(pattern.z));
            if (double(sample_index) >= start && double(sample_index) < end)
                return vec2(sample_index - float(start), exception_line);
            if (double(sample_index) >= end)
                clock -= double(exception.y);
        }
        double pair_clocks = double(pattern.x + pattern.y);
        double pair = floor(clock / pair_clocks);
        line = float(pair * 2.0lf + (clock - pair * pair_clocks >= double(pattern.x) ? 1.0lf : 0.0lf));
        if (line >= 0.0 && line < ceil(pattern.w)) {
            double start = ceil(double(raster_clock_start(line, pattern, exception_span)) * width / double(pattern.z));
            double end = ceil(double(raster_clock_start(line + 1.0, pattern, exception_span)) * width / double(pattern.z));
            if (start <= double(sample_index) && double(sample_index) < end)
                return vec2(sample_index - float(start), line);
        }
        if (exception_span.y == 0 && line >= ceil(pattern.w)) {
            float start = float(ceil(double(raster_clock_start(line, pattern, exception_span)) * width / double(pattern.z)));
            return vec2(sample_index - start, line);
        }
    }

    float low = 0.0;
    float high = floor(pattern.w);
    while (low < high) {
        float middle = floor((low + high + 1.0) * 0.5);
        double start = ceil(double(raster_clock_start(middle, pattern, exception_span)) * width / double(pattern.z));
        if (start <= double(sample_index))
            low = middle;
        else
            high = middle - 1.0;
    }
    float start = float(ceil(double(raster_clock_start(low, pattern, exception_span)) * width / double(pattern.z)));
    return vec2(sample_index - start, low);
}

#endif
