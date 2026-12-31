vec4 presentation_texture_pattern(ivec2 p, uint pattern)
{
    if (pattern == 0u)
        return vec4(float(p.x % 16) / 15.0, float(p.y % 4) / 3.0,
                    float((p.x / 16) % 8) / 7.0, 1.0);
    if (pattern == 1u)
        return vec4(float((p.x + p.y) % 2), float((p.x / 7) % 2),
                    float((p.y / 5) % 2), 1.0);
    return vec4(float(p.x % 31 == 0), float(p.y % 17 == 0),
                float((p.x + 3 * p.y) % 29 == 0), 1.0);
}
