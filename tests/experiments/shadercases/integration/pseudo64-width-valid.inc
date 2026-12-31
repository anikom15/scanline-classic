bool experiment_width_positive(vec3 parts)
{
    return parts.x > 0.0;
}

bool experiment_width_valid(vec3 parts)
{
    return experiment_width_positive(parts) && !isinf(parts.x);
}
