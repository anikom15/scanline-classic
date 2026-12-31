#include "pseudo64-profile-raster.inc"

bool experiment_pixel_geometry(int mode, float height, uint frame, float field,
                               out ExperimentGeometry geometry)
{
    if (mode != 0)
        return experiment_geometry_profile(mode, height, frame, field, geometry);
    uint width;
    uvec2 clock;
    if (!experiment_width_profile(mode, width, clock))
        return false;
    float nominal = uintBitsToFloat(width);
    if (!(nominal >= 1.0 && nominal < 16777216.0 && nominal == floor(nominal)))
        return false;
    uint clocks = uint(nominal);
    geometry = ExperimentGeometry(clocks, clocks, clocks, 16777215.0 / nominal, 0u, 0);
    return true;
}

bool experiment_pixel_descriptor(float width, vec4 pattern, ivec2 span, ivec2 exception,
                                 out ExperimentGeometry geometry)
{
    if (!(width >= 1.0 && width < 16777216.0 && width == floor(width)))
        return false;
    if (span.x == -1) {
        uint nominal = uint(width);
        geometry = ExperimentGeometry(nominal, nominal, nominal, 16777215.0 / width, 0u, 0);
        return true;
    }
    if (span.x < 0 || span.y < 0 || span.y > 1
        || !(pattern.x >= 1.0 && pattern.x < 16777216.0 && pattern.x == floor(pattern.x))
        || !(pattern.y >= 1.0 && pattern.y < 16777216.0 && pattern.y == floor(pattern.y))
        || pattern.z != width || !(pattern.w > 0.0 && pattern.w < 16777216.0)
        || (span.y == 1 && (exception.x < 1 || float(exception.x) > ceil(pattern.w))))
        return false;
    geometry = ExperimentGeometry(uint(pattern.x), uint(pattern.y), uint(width), pattern.w,
        span.y == 1 ? uint(exception.x) : 0u, span.y == 1 ? exception.y : 0);
    return true;
}

float experiment_pixel_clock_start(float line, ExperimentGeometry geometry)
{
    float odd = float(geometry.odd);
    float even = float(geometry.even);
    float pairs = floor(line * 0.5);
    float clocks = odd == even ? line * odd
        : pairs * (odd + even) + (line - pairs * 2.0) * odd;
    if (geometry.exception_line != 0u && line >= float(geometry.exception_line))
        clocks += float(geometry.exception_delta);
    return clocks;
}

vec2 experiment_pixel_line_range(float line, ExperimentGeometry geometry)
{
    float start = experiment_pixel_clock_start(line, geometry);
    float end = experiment_pixel_clock_start(line + 1.0, geometry);
    return vec2(start, end - start);
}

vec2 experiment_pixel_position(float sample_index, ExperimentGeometry geometry)
{
    float nominal = float(geometry.nominal);
    if (geometry.exception_line == 0u
        && geometry.odd == geometry.nominal && geometry.even == geometry.nominal) {
        float line = floor(sample_index / nominal);
        return vec2(sample_index - experiment_pixel_clock_start(line, geometry), line);
    }

    float clock = sample_index;
    if (geometry.exception_line != 0u) {
        float exception_line = float(geometry.exception_line - 1u);
        float start = experiment_pixel_clock_start(exception_line, geometry);
        float end = experiment_pixel_clock_start(exception_line + 1.0, geometry);
        if (sample_index >= start && sample_index < end)
            return vec2(sample_index - start, exception_line);
        if (sample_index >= end)
            clock -= float(geometry.exception_delta);
    }
    float pair_clocks = float(geometry.odd + geometry.even);
    float pair = floor(clock / pair_clocks);
    float line = pair * 2.0 + (clock - pair * pair_clocks >= float(geometry.odd) ? 1.0 : 0.0);
    if (line >= 0.0 && line < ceil(geometry.lines)) {
        float start = experiment_pixel_clock_start(line, geometry);
        float end = experiment_pixel_clock_start(line + 1.0, geometry);
        if (start <= sample_index && sample_index < end)
            return vec2(sample_index - start, line);
    }
    if (geometry.exception_line == 0u && line >= ceil(geometry.lines))
        return vec2(sample_index - experiment_pixel_clock_start(line, geometry), line);

    float low = 0.0;
    float high = floor(geometry.lines);
    while (low < high) {
        float middle = floor((low + high + 1.0) * 0.5);
        float start = experiment_pixel_clock_start(middle, geometry);
        if (start <= sample_index)
            low = middle;
        else
            high = middle - 1.0;
    }
    return vec2(sample_index - experiment_pixel_clock_start(low, geometry), low);
}
