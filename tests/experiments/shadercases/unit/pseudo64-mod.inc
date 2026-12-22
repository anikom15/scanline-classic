// Experimental unsigned integer-limb arithmetic for timing residues below 2^53.
#ifndef EXPERIMENT_PSEUDO64_MOD_INC
#define EXPERIMENT_PSEUDO64_MOD_INC
bool experiment_ge(uvec2 a, uvec2 b)
{
    return a.y > b.y || (a.y == b.y && a.x >= b.x);
}

uvec2 experiment_sub(uvec2 a, uvec2 b)
{
    return uvec2(a.x - b.x, a.y - b.y - uint(a.x < b.x));
}

uvec2 experiment_sum(uvec2 a, uvec2 b)
{
    uint low = a.x + b.x;
    return uvec2(low, a.y + b.y + uint(low < a.x));
}

uvec2 experiment_add_mod(uvec2 a, uvec2 b, uvec2 modulus)
{
    uvec2 remaining = experiment_sub(modulus, b);
    return experiment_ge(a, remaining) ? experiment_sub(a, remaining) : experiment_sum(a, b);
}

bool experiment_bit(uvec2 value, uint bit)
{
    if (bit < 32u)
        return ((value.x >> bit) & 1u) != 0u;
    return ((value.y >> (bit - 32u)) & 1u) != 0u;
}

uvec2 experiment_remainder(uvec2 value, uvec2 modulus)
{
    if (modulus == uvec2(1u, 0u))
        return uvec2(0u);
    uvec2 result = uvec2(0u);
    for (int bit = 52; bit >= 0; --bit) {
        result = experiment_add_mod(result, result, modulus);
        if (experiment_bit(value, uint(bit)))
            result = experiment_add_mod(result, uvec2(1u, 0u), modulus);
    }
    return result;
}

uvec2 experiment_multiply_mod(uvec2 a, uvec2 b, uvec2 modulus)
{
    a = experiment_remainder(a, modulus);
    uvec2 result = uvec2(0u);
    for (uint bit = 0u; bit < 53u; ++bit) {
        if (experiment_bit(b, bit))
            result = experiment_add_mod(result, a, modulus);
        a = experiment_add_mod(a, a, modulus);
    }
    return result;
}

#endif
