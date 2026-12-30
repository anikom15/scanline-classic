#include "p64-real.inc"
#include "timing-carrier-data.inc"

#ifndef P64_PROFILE_INC
#define P64_PROFILE_INC

// Validity tag used for generated and unprofiled profile carrier-tick records.
const uint P64_PROFILE_VALID = 1u;
// Invalidity tag used when a profile mode does not exist.
const uint P64_PROFILE_INVALID = 0u;

// Profile carrier tick count with an explicit validity tag.
//
// Fields:
//   - `valid`: `P64_PROFILE_VALID` when the lookup succeeded
//   - `value`: exact low-first carrier-tick limbs, or zero when invalid
struct P64ProfileCarrierTicks {
    uint valid;
    uvec2 value;
};

// Looks up a profile's integer carrier tick count.
//
// Parameters:
//   - `mode`: generated timing mode; zero selects the unprofiled profile
//
// Returns: valid tag and low-first tick limbs, or invalid tag and zero limbs
P64ProfileCarrierTicks p64_profile_carrier_ticks(int mode)
{
    uvec2 value;
    bool valid = timing_profile_subcarrier_ticks_parts(mode, value);
    return P64ProfileCarrierTicks(
        valid ? P64_PROFILE_VALID : P64_PROFILE_INVALID,
        valid ? value : uvec2(0u)
    );
}

#endif
