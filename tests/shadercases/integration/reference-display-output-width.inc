// Test-only binary64 reference for fixed-rate half-width scaling.
double display_component_output_width(double working_width)
{
    return max(1.0lf, working_width * 0.5lf);
}
