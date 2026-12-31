#include "pseudo64-width-valid.inc"

bool experiment_beam_transport_valid(vec4 chunks)
{
    return chunks.x > 0.0 && !any(isnan(chunks)) && !any(isinf(chunks))
        && chunks.w == 0.0 && experiment_width_valid(chunks.xyz);
}

float experiment_beam_output_width(vec4 chunks)
{
    return max(chunks.x * 0.5, 1.0);
}
