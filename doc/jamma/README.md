# Arcade General (JAMMA) notes

Working notes for the plan in [JAMMA_TIMING.md](../JAMMA_TIMING.md). The plan stays the
source of truth for the design; these notes record what was built, what was checked, and where
the implementation departs from the plan's wording.

## Notes by step

| Step | Notes | Status |
| --- | --- | --- |
| 1 | [Derivation model](step-1-derivation-model.md) | Done |
| 2 | [Retire profile 0](step-2-retire-profile-0.md) | Done |
| 3 | [Arcade Timing send](step-3-arcade-send.md) | Done |
| 4 | [SD presets](step-4-sd-presets.md) | Done |
| R | [Timing refinement](timing-refinement-plan.md), done before the rest of step 5 | Done |
| 5 | [Medium presets](step-5-medium-presets.md) | Done |
| 6 | [High presets](step-6-high-presets.md) | Done |
| 7 | [Documentation and final validation](step-7-documentation-and-validation.md) | Done; D3D12 vertical check deferred |

## Deviation log

Every departure from the plan's text, with its reason, is listed in the step's notes. Summary:

- Step 1: the clock-factor error is computed as `|clocks - exact| / exact`, which equals the
  plan's `|clocks / exact - 1|` in exact arithmetic. See the step notes for why.
- Step 1: the Python tests run the GLSL on the GPU through the Vulkan harness, as the other
  pure-function tests do, rather than a separate Python reference.
