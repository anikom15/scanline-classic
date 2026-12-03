# Testing Plan

## Goal and scope

The highest-priority test is the timing contract: given a reported input
texture size and FPS, select a timing mode and verify the resulting timing and
contract values against `presetdata/timing-profiles.json`, for every profile.
The JSON is the source of truth for these tests; passing them does not
independently establish that its values match hardware.

Keep timing generation and contract tests in `tests/timing/`, individual
self-contained function tests in `tests/unit/test_<source_filename>.py` with
`test_<function>[_<case>]` names, and behavior spanning functions or components
in `tests/integration/`. See [CONTRIBUTING.md](../CONTRIBUTING.md) for commands
and test-writing guidance.

Do not add tests merely for visual output, fixed preset or pipeline inventories
or layouts, or checks better covered by lint or IDE tooling. Behavioral tests
of the lint implementation itself remain appropriate. A numerical invariant
can be worth testing even when the larger feature also has a visual effect.

## Current baseline

- `tests/timing/test_timing_catalog.py` reads the catalog and independently
  derives selection and contract expectations. It exercises all current six
  profiles and 22 modes via explicit selection, and tests automatic selection
  over a set of sizes, FPS values and region overrides. It checks clock rates,
  field geometry, parity, phase, horizontal placement, raster boundaries and
  presentation capacity; it also checks a valid catalog mutation and a
  progressive mode without optional metadata.
- `tests/timing/test_timing_profiles.py` and `test_contract_timings.py` retain
  focused validation and regressions, including invalid catalogs, exceptional
  lines, fractional clocks, large field counts and mode switches.
- Unit suites cover selected filter-generation, shader-lint, noise and Famicom
  functions. Integration suites cover filter generation, noise sampling and
  region-dependent behavior.
- Shader-derived tests compile selected generated or extracted functions with
  a C++17 compatibility harness. They do not execute complete Slang shaders or
  GPU rendering, and exhaustive parameter-combination coverage is not implied.
  The timing suite requires `g++` and fails without it; other shader-derived
  suites currently skip.

## Remaining work, in priority order

### 1. Complete catalog-to-contract coverage

- [ ] Track automatic-selection witnesses for every catalog mode and check
  their contract outputs against JSON-derived expectations. The existing
  automatic-selection matrix verifies selected modes but does not assert that
  every mode is reached automatically. If a future mode is intentionally
  explicit-only, document that rather than inventing an invalid input.
- [ ] Derive cases for all selection-rule dimensions, including area, from
  catalog rules. Test thresholds on both sides and at equality, overlapping
  rule priority, defaults and applicable region remaps. Add valid synthetic
  catalog rules where a rule form is not present in the current data; include
  adjacent representable float32 FPS values at boundaries rather than relying
  only on larger offsets. Keep the expected selector independent of generated
  shader logic.
- [ ] Extend the JSON-driven harness to cover currently unasserted contract
  outputs where relevant: `contract_data_length`,
  `contract_pixel_packed_width`, `contract_pixel_texture_fits`,
  `contract_display_frame_width`, `contract_line_carry_clocks`,
  `contract_frame_width_at_sample_rate`, and `contract_hsync_sample_offset`.
  Check packed capacity and rounding boundaries, and derive deskew from the
  physical line boundary rather than a rounded stored sample boundary.
- [ ] Exercise working/output sample-rate and width behavior beyond the
  existing 32/16 MHz cases, including zero-value fallback and representative
  fractional widths. Compare to independent calculations for each applicable
  catalog mode, not to another shader getter.
- [ ] Broaden valid catalog mutation tests to cover selection rules, remaps,
  raster line patterns and overrides, and clock/field values independently.
  Check that each mutation changes the corresponding observed behavior.
  Extend invalid-input tests for relevant selector and generator boundaries,
  including fractional and non-finite inputs where supported by the API;
  assert the documented behavior rather than assuming a new policy.

**Acceptance:** every applicable catalog profile and mode has a reported-input
selection case and independently checked contract results, with explicit-only
exceptions documented. New cases cover the named API behavior and boundaries,
fail on a representative defect, and run in the timing suite. Do not modify
profile data merely to make tests pass.

### 2. Add focused numerical unit tests

- [ ] Add `tests/unit/test_dsp.py` for useful numerical behavior in
  `shaders/include/dsp.inc`. `dyadic_max_lod` currently has checks inside the
  noise integration test, but no dedicated unit test: cover small and
  non-power-of-two lengths, powers of two, the 20-level limit and the quality
  cap. Move or retain integration assertions only when they test an actual
  relationship.
- [ ] Consider direct deterministic tests of `fetch_input_sample` for
  repeat-edge clamping and row boundaries using a representative texture-fetch
  fixture. Existing noise integration exercises it indirectly; a mock does not
  validate GPU texture behavior.
- [ ] Add independent phase/wrapping cases for `carrier_phase` if its numerical
  contract is needed. The function currently uses `EPS` from outside
  `dsp.inc`; account for that dependency explicitly in any fixture rather than
  presenting it as self-contained.
- [ ] Select other self-contained functions for unit tests based on meaningful,
  independently calculable behavior and edge cases, not a goal of testing
  every function or constant.

### 3. Maintain useful integration and regression tests

- [ ] Review existing integration tests for behavioral value and robustness.
  Prefer observable relationships and independent expectations over exact
  source-string substitutions or implementation-coupled comparisons; retain
  focused regressions when they protect a real failure.
- [ ] Review specialized fixed-reference timing regressions against the
  catalog-driven suite. Retain independently sourced values or cases that
  exercise distinct failure modes; consolidate only genuinely redundant cases.
- [ ] Decide whether non-timing shader-derived suites should also fail when
  `g++` is unavailable, rather than silently skipping coverage. Make any
  change explicit in CI and contributor guidance.

## Validation for future changes

Run the relevant suite during development and full unittest discovery before
review. Run shader lint and build checks when their respective source changes
require them. A passing C++ harness is evidence for the modeled functions,
not proof of actual shader compilation, driver behavior or visual correctness.
