# RetroArch nightly compiler compatibility

## Scope and status

On December 21, 2026, targeted compilation tests used RetroArch 1.22.2
nightly, Git `9561845`, with RSLC, Vulkan, and Windows D3D12. Tests selected
one preset at a time; they did not cover every shader or preset. Compilation
smoke tests do not establish numerical or visual correctness.

The PC Engine `pceav-send` consumer preset failed on nightly Vulkan with
multiple two-channel format lookup errors and then failed to compile
`send-timing.slang` because RSLC rejected `dvec4`. The test used configured
SFC content to exercise compilation, not to validate PC Engine rendering.
The failures below are separate: fixing one does not establish that the others
are fixed.

## Two-channel format lookup

**Observed:** Nightly Vulkan and D3D12 reported
`Failed to find format "R16G16_SFLOAT"` for the `display-cv.slang` harness.
Stable Vulkan accepted the same format in that harness. The production
`pceav-send` smoke test reported five such errors before shader compilation.
The format lookup error can cause an unintended render-target format even when
the shader itself compiles.

**Cause:** In RetroArch Git `9561845`,
[`glslang_find_format`](https://github.com/libretro/RetroArch/blob/9561845/gfx/drivers_shader/glslang_util.c#L1133)
checks `fmt[5]` for the underscore in `R16G16_*`; the underscore is at index
6. The `R32G32_*` branch has the same indexing defect. Fifteen source
`.slang` files declared `R16G16_SFLOAT` at the time of this investigation;
this is a count of declarations, not a complete count of affected presets.

**Candidates:** Correct both lookup branches in RetroArch and add tests for
valid and invalid two-channel formats. Retest both graphics drivers and verify
the actual render-target format. Replacing two-channel formats with
four-channel formats could avoid this lookup but increases resource usage and
requires separate behavioral validation; it has not been adopted.

[RetroArch #20365](https://github.com/libretro/RetroArch/issues/20365) tracks
the defect; [PR #20366](https://github.com/libretro/RetroArch/pull/20366)
corrects both index checks. Focused Windows regression tests cover the affected
two-channel formats and adjacent four-channel formats; the fix has not yet
been validated in a running RetroArch build on Vulkan or D3D12. The compilation
harness reports the exact nightly format diagnostic as an expected failure;
other errors still fail the case, even if they may be consequences.

## RSLC double-vector types

**Observed:** Nightly Vulkan rejected the vertex stage of `send-timing.slang`
with `expected a type, got dvec4` in generated `timing-profiles.inc`.
The standalone `frameh.slang` harness failed at the same declaration.

**Scope:** [`generate_timing_profiles.py`](../scripts/generate_timing_profiles.py)
emits double-vector field-clock numerators and denominators and a `dvec2`
pixel ratio. The profile contract and its consumers depend on these values.
The observed first error establishes that `dvec4` is rejected in this build;
it does not establish that replacing only that declaration will compile the
rest of the shader.

**Priority:** Replace the double vectors with scalar `double` values. Field
clock numerators and denominators each contain progressive/interlaced and
even/odd values; select the required values without narrowing them. Represent
the pixel-clock ratio's numerator and denominator as separate scalars. Update
the generator, its IDE declarations, the contract, and `famicom-special`
together, preserving the existing invalid-mode behavior and arithmetic order.
The exact scalar interface remains to be determined.

Validate profile-derived field durations and phase boundaries, including both
scan modes, field parities, fixed clocks, and fractional ratios. Then compile
individual affected shaders on stable and nightly Vulkan, one preset at a
time. Compilation alone does not establish numerical equivalence. Changes to
RSLC or compiler fallback are not being considered for this blocker now.

## RSLC D3D12 double output

**Observed:** The `display-ybr-filter.slang` harness reached RSLC on nightly
D3D12, but reported `only the SPIR-V destination takes double` followed by
`No HLSL with tables ... nothing else prints it`. This is a failure to provide
the HLSL and reflection tables required by that path, not proof that the
shader's double arithmetic is numerically correct on D3D12.

**Scope:** Shaders that genuinely require double precision remain blocked on
this tested RSLC HLSL path. Float-only users of the timing texture can avoid
unnecessary double declarations by including
[`timing-send-read.inc`](../shaders/include/timing-send-read.inc). After that
split, targeted nightly D3D12 harnesses for `framev`, `phosphor-trichrome`,
and `send-display-setup` passed using RSLC's HLSL and tables directly.

**Direction:** Preserve the required precision using shader-side arithmetic
that RSLC can translate to HLSL. Changes to RSLC's double support and a
glslang/SPIRV-Cross fallback are not being considered.

### Stitched singles

A high/low pair of binary32 values can carry roughly 48 significant bits, but
is not a general binary64 replacement. For example, splitting the valid width
`0x1.0000008000008p+0` into a nearest binary32 high part and a binary32
residual loses `2^-49`. The current
[`frame-width-transport.inc`](../shaders/include/frame-width-transport.inc)
uses three floats to retain binary64 width bits over its documented range.
Keeping those three components without reconstructing a `double` is a possible
starting point, but preserving their storage bits alone does not implement
addition, multiplication, division, comparison, `floor`, or `ceil`.

Exact boundaries matter: the profile-derived SFC PAL CPU reference gives
line 237's boundary as 486086 with a binary64 width and 486087 with a
binary32 width. For line 234, narrowing the product changes the boundary
from 479934 to 479933. These are CPU reference results, not GPU validation.
Any expansion arithmetic must preserve boundary decisions and the existing
binary64 rounding behavior where that behavior is part of the contract.

Error-free float transforms depend on compiler and hardware behavior. In the
tested RetroArch revision, RSLC's
[HLSL emitter](https://github.com/libretro/RetroArch/blob/9561845/libretro-common/gfx/shaders/rslc_emit.c)
translates GLSL `fma` to HLSL `mad`; Microsoft documents that
[`mad` need not be fused](https://learn.microsoft.com/en-us/windows/win32/direct3dhlsl/mad).
An algorithm requiring a fused residual therefore cannot assume `fma` is
exact on this path. Reassociation, contraction, and subnormal handling also
require verification on the actual compiler and GPU. Two-float arithmetic is
not established as sufficient, and three-float arithmetic is not automatically
equivalent to IEEE binary64.

### Other shader-side approaches

- **Bounded integer or rational arithmetic:** Use multiple 32-bit limbs for
  exact field-clock and phase calculations, and compute raster boundary
  decisions from bounded integer representations where feasible. This avoids
  float reassociation for those operations, but is a larger rewrite and must
  reproduce the existing rounding and invalid-input behavior, not merely an
  idealized rational result. RSLC's tested HLSL emitter rejects GLSL
  `umulExtended`, so limb multiplication cannot assume that builtin works.
- **Operation-specific decomposition:** Carry a split width or local residual
  through the critical raster and resampling calculations, using floats only
  after a bounded precision analysis. This may cost less than a general
  software floating-point implementation but needs proofs and boundary tests
  for each use; an unchecked float downgrade is not sufficient.
- **Software binary64:** Emulate the necessary double operations with integer
  limbs if preserving binary64 semantics cannot be achieved more narrowly.
  This has the broadest potential coverage but substantial implementation and
  performance costs; it has not been prototyped.

The changes affect generated profile math, timing sends, raster mapping, and
display sampling, not just the texture representation. Start with a focused
precision prototype for frame-width boundary and phase operations, compare
against independent profile-derived references and the existing binary64
behavior, then test actual shader results and compilation on stable and
nightly Vulkan and Windows D3D12. Measure performance before choosing a
general representation. None of these candidates has yet been validated on
the RSLC D3D12 path.

## Double rounding precision risk

Earlier offline D3DCompile investigation found `floor(double)` lowering
through float conversion and precision-loss warnings for `ceil(double)`.
This is a numerical correctness risk, not the cause of the RSLC HLSL failure
above. It has not been revalidated on the new RSLC D3D path, which currently
cannot emit HLSL for the double-using shader.

Frame-width and boundary calculations can be sensitive to binary32 rounding.
[`frame_width_precision_reference.py`](../tools/frame_width_precision_reference.py)
provides a profile-derived SFC PAL reference and CPU experiment; it does not
validate shader translation or GPU results. Investigate range-checked exact
rounding or another precision-preserving implementation, and compare actual
GPU results against independent profile-derived boundary cases before relying
on it. Do not replace doubles with floats merely to make compilation pass.

## Already addressed during investigation

- RSLC Vulkan rejected `isinf(double)`. The positive finite width check now uses
  a comparison with the binary64 maximum in
  [`frame-width-transport.inc`](../shaders/include/frame-width-transport.inc).
  The `display-ybr-filter` harness subsequently passed nightly Vulkan and
  stable Vulkan and D3D12 compilation checks.
- The float-only timing reader split avoids importing double declarations into
  consumers that do not need them, without narrowing the transported width.
  The full timing interface remains available to double-using consumers.

These are compilation results, not proof of GPU numerical equivalence.

## Reproduction and follow-up

Configure local RetroArch installations and use the single-shader workflow in
[`CONTRIBUTING.md`](../CONTRIBUTING.md#single-shader-compilation). Generate
and run one harness at a time, selecting the relevant release and driver.
Useful targets are `display-cv.slang` for format lookup, `send-timing.slang`
for double-vector parsing, and `display-ybr-filter.slang` for D3D12 double
output. Use a regular preset compilation test separately for integration.
After fixes, check both the reported errors and the actual selected output
formats, then validate numerical behavior on the target GPU.

Representative local logs from this investigation are retained under
`var/retroarch-test-logs/`: `run-0dmv2t0b` (nightly Vulkan format),
`run-72_wunw6` (nightly D3D12 format), `run-ywgq5n_4` (production Vulkan
preset), and `run-9xsjh57s` (nightly D3D12 double output). These are local
development artifacts, not distributed test fixtures.
