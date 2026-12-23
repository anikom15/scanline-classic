#include "timing-profiles.inc"
#include "p64-profile.inc"
#include "p64-phase-fast.inc"

#ifndef P64_PHASE_INC
#define P64_PHASE_INC

// Computes the initial subcarrier phase from exact profile field clocks.
//
// Parameters:
//   - `mode`: generated timing mode; zero selects the legacy phase behavior
//   - `source_height`: source height used to select progressive or interlaced timing
//   - `frame_count`: zero-based frame index used for field parity
//   - `field_odd`: field-selection input; values greater than one half toggle parity
//   - `phase_zero`: phase offset in degrees, restricted to [-180, 180]
//   - `receiver_carrier_parts`: decimal carrier limbs, or a negative first component
//     to use the profile carrier
//
// Returns: fractional cycles in [0, 1), or quiet NaN for unsupported inputs
float p64_initial_subcarrier_phase_frac(
    int mode, float source_height, uint frame_count, float field_odd,
    float phase_zero, vec3 receiver_carrier_parts)
{
    if (mode == 0) {
        P64Real phase = p64_real_div(
            p64_real_from_f32(phase_zero), p64_real_from_u32(360u));
        return p64_real_to_f32(p64_real_fract(phase));
    }

    float phase;
    if (p64_phase_try_fast(
            mode, source_height, frame_count, field_odd, phase_zero,
            receiver_carrier_parts, phase))
        return phase;
    return uintBitsToFloat(0x7fc00000u);
}

#endif
