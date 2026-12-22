// Experimental FP32 expansion for the uniform raster boundary only.
#ifndef EXPERIMENT_PSEUDO64_RASTER_INC
#define EXPERIMENT_PSEUDO64_RASTER_INC
vec2 experiment_two_sum(float a, float b)
{
    precise float sum = a + b;
    precise float b_virtual = sum - a;
    precise float error = (a - (sum - b_virtual)) + (b - b_virtual);
    return vec2(sum, error);
}

vec2 experiment_add(vec2 value, float term)
{
    vec2 sum = experiment_two_sum(value.x, term);
    precise float tail = value.y + sum.y;
    return experiment_two_sum(sum.x, tail);
}

vec2 experiment_product(float a, float b)
{
    precise float product = a * b;
    precise float a_split = 4097.0 * a;
    precise float b_split = 4097.0 * b;
    precise float a_high = a_split - (a_split - a);
    precise float b_high = b_split - (b_split - b);
    precise float a_low = a - a_high;
    precise float b_low = b - b_high;
    precise float error = ((a_high * b_high - product) + a_high * b_low + a_low * b_high) + a_low * b_low;
    return vec2(product, error);
}

float experiment_raster_start(vec3 width, float line, bool round_binary64)
{
    vec2 leading = experiment_product(width.x, line);
    vec2 middle = experiment_product(width.y, line);
    float base = floor(leading.x);
    vec2 residual = experiment_two_sum(leading.x - base, leading.y);
    residual = experiment_add(residual, middle.x);
    residual = experiment_add(residual, middle.y);
    precise float final_term = width.z * line;
    residual = experiment_add(residual, final_term);
    float adjustment = ceil(residual.x);
    if (residual.x == adjustment && residual.y > 0.0)
        adjustment += 1.0;
    if (round_binary64) {
        float previous = adjustment - 1.0;
        float integer = base + previous;
        if (integer >= 1.0) {
            // Tested integer boundaries are below 2^24, so ties round to the integer.
            uint exponent = (floatBitsToUint(integer) >> 23u) & 255u;
            float half_ulp = uintBitsToFloat((exponent - 53u) << 23u);
            precise float distance = (residual.x - previous) + residual.y;
            if (distance > 0.0 && distance <= half_ulp)
                adjustment = previous;
        }
    }
    return base + adjustment;
}

#endif
