# Stage Template Migration Plan

## Goal

Replace includes that define shader entry points with ordinary procedures.
Each `.slang` owns its vertex and fragment stages, interfaces and `main`
functions. Shared procedures should have explicit inputs and outputs, avoid
hidden shader globals, and be composed by their consumers. Preserve shader
names, formats, parameters, bindings, varying locations, signal domains,
diagnostics and numerical behavior.

## Priorities

0. Establish the convention and a validation baseline. For each migrated
   family, compile all affected vertex and fragment variants with generated
   runtime includes and representative options, and exercise behavior with
   focused tests where practical. Validate in RetroArch as well: standalone
   compilation does not establish its preprocessing, reflection, driver or
   rendering behavior.
1. Pilot on the RF filter fragment and shared RF vertex stage. Cover TX and RX
   filters as well as composite-to-IQ and IQ-to-composite conversion.
2. Migrate transmission noise: trace, pixel, DSP and IQ domains, including
   debug paths. Adapt tests that extract the old fragment entry point.
3. Migrate the system Y/C encoder and system bandlimit variants, preserving
   pixel versus DSP domains and the filter-tap generator's source inputs.
4. Migrate the display component and RGB filters, then beam geometry. Preserve
   SD/VGA behavior, conversion, deskew and stage interfaces.
5. Once all families are migrated, remove the stage-template lint exception
   and reject `main` in includes. Update authoring guidance and lint tests.

Migrate one family at a time; do not introduce a new macro-driven stage
template or duplicate substantial filter algorithms merely to relocate an
entry point.

## Progress

- The RF filter and conversion shaders now own their stages, interfaces and
  entry points. Frame bookkeeping, filter design, filtering and interpolation are
  shared procedures; generated tap caps remain the source of loop limits.
- RF frame and filter behavior have focused C++ harness tests. The four RF
  shaders have also been compiled and linked with generated runtime includes,
  both with and without `OPTION_DEBUG`. RF timing and filter semantics now use
  push constants instead of UBO members, changing the reflected block layout;
  their parameter metadata and shader stage interfaces remain unchanged.
- That compilation used a temporary include-expansion adapter, not RetroArch's
  shader loader. A reusable compile check and RetroArch reflection/rendering
  verification remain open; do not treat this baseline as GPU validation.

## Filter-tap contract

Use the generated declarations in `shaders/include/filter-taps.inc` for
filter loop caps and coefficient arrays, and the relevant filter-design
helpers for runtime tap counts. Do not hardcode filter tap counts or loop
limits. The source include is an IDE-only prototype; runtime values are
generated under `out/shaders/include/`. When a filter design or its source
location changes, update the generator and prototype together.

`tests/unit/test_generate_filter_taps.py` tests the tap-calculation functions.
`tests/integration/test_filter_generation.py` checks the generated declarations
against the prototype and exercises generator inputs.

## Acceptance

- Migrated includes contain neither stages nor `main`; reusable procedures make
  their data dependencies explicit.
- All affected variants compile with generated includes and preserve their
  stage interfaces and parameter metadata. Record any validation limitations.
- Focused behavioral tests, shader lint and the strict lint-gated build pass.
- No generated runtime shader files are added to source control.
