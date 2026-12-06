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
2. **Validated.** Migrate transmission noise:
   trace, pixel, DSP and IQ domains, including debug paths. Adapt tests that
   extract the old fragment entry point.
3. **Validated.** Migrate the system Y/C encoder and system bandlimit variants, preserving
   pixel versus DSP domains and the filter-tap generator's source inputs.
   YC3 represents digital modulation: it has no carrier leakage or IQ
   gain/phase imbalance or differential gain/phase and carries B-Y and R-Y
   without analog U/V coefficients. Setup scaling and carrier distortion
   remain available.
4. **Validated.** Migrate the display component
   and RGB filters, then beam geometry. Preserve SD/VGA behavior, conversion,
   deskew and stage interfaces.
5. **Implemented.** Remove the stage-template lint exception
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
- RF shader path compilation and rendering have been validated. A reusable
  compile check and RetroArch reflection verification remain open.
- The trace, pixel, DSP and IQ noise shaders now own their stages, interfaces
  and entry points. Frame bookkeeping, sampling, random streams and rendering
  are shared explicit-input procedures; the former stage template is removed.
  Production and debug rendering have separate entry points; debug controls and
  their entry point are guarded by `OPTION_DEBUG` in `noise-render-debug.inc`.
  Their timing and subframe semantics moved from the UBO to push constants.
  Reflected push sizes are 100/120 bytes for trace and 92/112 bytes for the
  other variants (without/with debug); reflected semantic types, parameter
  metadata and stage interfaces match the original.
- The four noise shaders compiled and linked with generated includes, debug
  on/off and sample counts 1, 11 and 21. The completed migration has been
  validated by the user. The standalone compile check used an include-expansion
  adapter rather than RetroArch preprocessing.

## Priority 2 status

- [x] Migrate trace, pixel, DSP and IQ stages and remove the shared stage template.
- [x] Separate production and debug rendering, preserving debug controls and defaults.
- [x] Adapt and pass focused frame, sampling, trace, noise and debug behavior tests.
- [x] Pass strict shader lint and standalone compilation/linking for all four
  variants with debug on/off and sample counts 1, 11 and 21. Compare parameter
  metadata, reflected semantic types and stage interfaces with the original.
- [x] Rerun the strict lint-gated build after the production/debug entry-point split.
- [x] User validation of the completed migration.

The reusable compile check noted in priority 0 remains open separately.

## Priority 3 status

- [x] Migrate the RGB and component Y/C encoders, pixel YC3 encoder, and
  RGB, CV and VGA bandlimit shaders; remove both stage templates.
- [x] Keep analog Y/C distortion separate from digital YC3 modulation. YC3
  does not consume S-video, leakage, imbalance or differential gain/phase
  semantics; existing parameter metadata is retained.
- [x] Move the bandlimit tap generator's threshold input to
  `shaders/include/sys-bandlimit-filter.inc`; verify generated declarations
  against the source prototype and test threshold changes.
- [x] Pass focused modulation, filtering and tap-generation tests and the
  strict lint-gated build. Compile and link encoder variants with debug on/off
  and bandlimit variants with debug and crispy options on/off, using generated
  includes and an include-expansion adapter.
- [x] User reports priority 3 sufficiently validated after the PC Engine
  pipeline changes.

The encoder and bandlimit timing semantics moved to push constants. Standalone
reflection reports 96/104-byte analog encoder, 72/80-byte YC3, and 92/96-byte
bandlimit blocks without/with debug. YC3 removes unused analog semantics and
varyings. Parameter metadata and the remaining stage declarations match the
prior shaders.

The YC3 shader expects Y, B-Y, and R-Y with separate sync in alpha (CSync or
TTL); `sys-sync`'s sync-on-green mode is not suitable for YBR. The PC Engine
composite and RF pipelines use `special-pce` to convert framed RGB to YBR
before sync generation and YC3 modulation.

## Priority 4 status

- [x] Move component/S-Video and SD/VGA RGB filter stages into their shaders,
  with explicit-input filtering and frame procedures. Keep YPbPr conversion
  distinct from S-Video color lock, and retain the separate filter designs.
- [x] Move SD/VGA beam stages into their shaders, with explicit geometry
  controls and sampling procedures. Remove all three stage templates.
- [x] Update tap-generator sources and documentation; test moved attenuation
  inputs, component conversion, row carry, and active/flat geometry.
- [x] Pass focused tests, strict lint and an isolated strict lint-gated build.
  Compile and link all six shaders with generated includes and debug on/off;
  cover crispy on/off for the filters and flat on/off for the beam. Compared
  parameter metadata/order, stage declarations and reflected semantic types
  against the original using a standalone include-expansion adapter.
- [x] User reports priority 4 validation successful.

Semantics moved from UBOs to push constants to satisfy strict layout checks.
At migration validation, standalone reflection reported push sizes of 112/124 bytes for component,
88/96 for SD RGB, 92/100 for VGA RGB (without/with debug), and 124 bytes
for both beam variants. The reflected semantic types and stage declarations
match the original, but offsets and block membership have changed.

## Priority 5 status

- [x] Remove the stage-template exception. Normal and strict lint reject stage
  declarations and `main` definitions or prototypes in `.inc` files.
- [x] Remove the unused-include exemption for `.inc` files containing `main`;
  retain it for full-shader wrappers that include `.slang` files.
- [x] Update authoring guidance and lint regression tests; pass normal and
  strict shader lint, the lint unit tests, and an isolated strict lint-gated build.

## Finalization follow-up

- [ ] Add the reusable shader compile check identified in priority 0.
- [ ] Verify RF reflection in RetroArch; standalone reflection and validated
  rendering do not independently establish its reflected block layout.

## RF pilot decisions

- Each shader owns its stages, interfaces, entry points and resource declarations.
  Keep shared frame bookkeeping, filtering and interpolation in procedural
  includes; do not introduce a replacement stage template.
- Pass shader state to shared procedures explicitly. Includes may compose
  helpers, but must explicitly include their dependencies outside their guards
  and all other preprocessor conditional blocks. Keep includes near the top,
  before the file's own declarations.
- Avoid trivial common boilerplate includes. Consolidate helpers used together
  when they form one cohesive API, as with `rf-filter.inc`.
- Eligible RF semantics moved to push constants, changing reflected block layout
  while preserving parameter metadata and stage interfaces. Check push-size
  limits and reflection rather than assuming block layouts remain unchanged.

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
