const float FAMICOM_PHASE_OFFSET_CYCLES_NTSC = -60.0 / 360.0;
const float FAMICOM_PHASE_OFFSET_CYCLES_PAL = -75.0 / 360.0;

bool phase_gate_high(const int color_phase, const int phase_index)
{
    return int(mod(float(color_phase + phase_index), 12.0)) < 6;
}

float famicom_phase_cycles(float sample_index, uvec2 carrier_operands,
    float initial_phase, float line, float pal_mode)
{
    uint numerator = carrier_operands.x;
    uint denominator = carrier_operands.y;
    if (denominator == 0u)
        return 0.0;
    uint step = (360u / denominator) * numerator;
    int degrees = int((uint(sample_index) % denominator) * step)
        + int(floor(initial_phase * 360.0 + 0.5))
        - (pal_mode > 0.5 ? 75 : 60) + 720;
    uint phase = uint(degrees % 360);
    if (pal_mode > 0.5 && (uint(line) & 1u) != 0u)
        phase = (360u - phase) % 360u;
    return float(phase) / 360.0;
}

int experiment_famicom_phase_index(float phase_cycles)
{
    return int(mod(floor(12.0 * phase_cycles + 1e-4), 12.0));
}
