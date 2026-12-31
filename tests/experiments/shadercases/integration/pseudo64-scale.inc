// Input must be a positive normal binary64 value whose half remains normal.
uvec2 experiment_pseudo64_half(uvec2 value)
{
    return uvec2(value.x, value.y - 0x00100000u);
}
