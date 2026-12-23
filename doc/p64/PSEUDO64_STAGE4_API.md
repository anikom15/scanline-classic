# Pseudo-FP64 Stage 4: Width and Profile API

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md) and [code-change map](PSEUDO64_STAGE4_MAPPING.md).

### Width contract API

The following stable shader-facing contracts guide the migration. Their
implementation is in progress; implementation and focused tests do not by
themselves constitute migration acceptance.

| Method or type | Contract |
| --- | --- |
| `P64Width` | Exact working value with two `uint` binary64 bits, low word first. Preserve finite values, signed zero, infinity and NaN classification; NaN payloads need not survive. This is the general exact-width fallback, not a required representation for unrelated methods. |
| `p64_width_from_f32(x)` | Convert a normal binary32 input exactly to `P64Width`, preserving zero, infinity and NaN classification. Use for binary32 pixel widths when the receiving method needs an exact width; pixel-only methods may instead accept binary32 directly. Subnormal conversion policy is an unresolved target-GPU obligation. |
| `p64_width_working(mode, working_mhz)` | Use the generated nominal width and binary64-rounded pixel clock. If the clock is invalid return NaN; otherwise choose the nominal fallback for a nonpositive or NaN rate. For a positive rate, perform the binary32 MHz-to-Hz multiplication, then the original separately rounded binary64 product and division and clamp to one. Preserve infinity and zero/fallback behavior. |
| `p64_width_output(mode, working_mhz, output_mhz)` | Use the output rate if it compares greater than zero, otherwise the working rate, and apply the same producer contract. |
| `p64_width_pack(width)` / `p64_width_unpack(parts)` | Preserve the existing three-binary32-component transport and its rounding order. Canonical finite widths in `[1, 2^31]` round-trip exactly; canonical NaN/infinity preserve classification. Keep the existing fourth timing texel component and validity checks. |
| `p64_width_positive(width)` / `p64_width_positive_finite(width)` | Match the original comparison and finite predicate, respectively; positive infinity is positive but not positive-finite. A consumer with validated canonical components may use the tested high-component path without reconstructing the bits. |
| `p64_width_half(width)` / `p64_width_half_min_one(width)` | Reproduce the original binary64 half operation, without or with the display clamp. For positive normal widths in `[1, 2^31]`, exponent adjustment is exact; use the general fallback and preserve original exceptional-value decisions elsewhere. |
| `p64_width_to_f32(width)` | Round the exact width to binary32 as the original cast does. A validated canonical transport can expose its high component directly when only that result is required. |
| `p64_uniform_length(width, height)` | Reproduce binary64 multiplication of the exact width and promoted binary32 height, binary64 ceiling, then binary32 conversion. Do not introduce the caller's separate minimum clamp into this method. |
| `p64_profile_storage_length(mode, height, frame, field, width, legacy)` | For generated modes retain the selected field-clock calculation, separately rounded binary64 multiplication and division, ceiling and binary32 result. Preserve the existing binary32 `ceil(legacy)` mode-zero fallback and invalid-mode result. |

Generated exact pixel-clock lookup returns its rounded binary64 bits rather
than a shader `double`; its mode-zero and invalid-mode behavior remains
unchanged. Stage 2's bounded implementation multiplies binary32
significands, divides with fixed-width limbs and guard/sticky ties-to-even,
and produces these width bits. For inputs outside an optimized method's
bounds but still supported, the general fallback operates on sign, exponent
and significand limbs, handles zero, infinity and NaN before arithmetic, and
normalizes with guard, round and sticky bits for ties-to-even conversions,
products and sums. Division uses bounded significand long division with the
same rounding and exponent/subnormal/overflow handling.
Ceiling clears fractional bits and adjusts according to sign before the
specified conversion; zero, infinity and NaN retain the original
classification. Optimized uniform and generated storage methods use the
existing bounded product/ratio and ceiling candidates, falling back to these
general operations when their bounds do not apply.
Packing follows the original high conversion and separately rounded residual
subtractions; unpacking performs the original two rounded additions. The
general arithmetic fallback and current width, uniform-length and generated
storage methods are implemented and GPU-tested; full caller-domain,
cross-device and migration acceptance remain open.

Current catalog widths at 0, 0.001, 16, 32 and 300 MHz are in
`[1, 19285]`; rate selection is monotone between positive endpoints for each
valid profile. The 300 MHz value is the VGA menu maximum, not a frequency
quantization. Other supported caller bounds and the fallback's exceptional
behavior remain acceptance obligations; do not silently clamp wider inputs.
Preserve the device-observed subnormal rate selection or explicitly resolve
its supported semantics rather than assuming flush-to-zero.

The [stage 2 width study](PSEUDO64_STAGE2_REPORT.md#implementation-feedback)
matches 5,914 sampled producer cases and tests generated clock bits; the
[packing study](PSEUDO64_STAGE2_REPORT.md#additional-arithmetic-and-subnormal-investigation)
and [stage 3 decoder](PSEUDO64_STAGE3_REPORT.md#texture-and-consumer-evaluation)
provide bounded transport evidence. The 17,928-record
[frame-state comparison](PSEUDO64_STAGE4_FRAME_CONSUMERS.md#shipped-frame-state-callers)
tests composed width forwarding for noise, RF and Sys-YC. These justify a
viable width strategy and interface mapping, not full acceptance of every
consumer. The shared working-width producer's bounded limb candidate is
priority **6, provisional**, including its existing nominal fallback. The
[working-width resolution](PSEUDO64_STAGE4_PRIORITY_WIDTH.md#working-width-priority-resolution)
disposes named priority-0 through priority-5 controls, including a rejected
three-term compensated quotient and an unrounded rational that cannot meet
the binary64 output contract. Other split, compensated and integer
alternatives remain **Deferred**, and full acceptance is **Not certified**.
Production currently uses the general P64 arithmetic rather than the
bounded candidate.
An alternative [rate-adjusted width contract](PSEUDO64_STAGE4_PRIORITY_WIDTH.md#rate-adjusted-fp32-width-alternative)
would instead make an FP32 width authoritative and adjust the effective
sample rate. Generated fixed-rate and runtime adjustable-rate candidates
have focused evidence, but are not implemented or interchangeable with
the exact-rate contract above. Coordinated producer, transport and consumer
changes are required before adopting it. The proposed changes for both
working and output geometry, including the versioned timing-send transport
and removal of redundant width packing, are specified in the
[implementation plan](PSEUDO64_API_IMPLEMENTATION_PLAN.md#rate-adjusted-width-implementation).
The exact transport and general fallback priorities remain unresolved.
The caller-specific [mode-zero uniform-length candidate](PSEUDO64_STAGE4_LENGTH_DESKEW.md#mode-zero-fixed-point-uniform-length)
uses priority-5 integer arithmetic with the originating rate and width scale.
It does not implement the general width/height signature above. The
[generated-storage](PSEUDO64_STAGE4_STORAGE_CLAMP.md#real-preset-storage-priorities-and-production-rounding-fix)
candidate remains provisional at priority 6, with selected lower-numbered
methods deferred. Keep the general API's original clamp and fallback
semantics when integrating either path.

### Width and length occurrence audit

The following explicit source lines are mapped as width or length changes,
not as claims that downstream raster, filter, phase or fitting arithmetic is
complete. Line numbers refer to the current source; a later audit must update
them if source changes. The previously counted 38 lines remain mapped under
the revised rule. The additional 83 are:

| Change | Source lines | Count |
| --- | --- | ---: |
| Width producer and uniform-length input interface | `contract.inc`: 48, 383, 385-388, 390, 419, 421-424, 426 | 13 |
| Exact clock lookup and declaration | `generate_timing_profiles.py`: 549-550, 553-554; `timing-profiles.inc`: 35 | 5 |
| Width transport and send interfaces | `frame-width-transport.inc`: 28, 33, 35, 39, 41; `timing-send.inc`: 44, 49, 54 | 8 |
| Generated width parameters | `generate_timing_profiles.py`: 688, 706, 749, 771 | 4 |
| Uniform and generated length arithmetic | `contract.inc`: 50; `generate_timing_profiles.py`: 700 | 2 |
| Forwarding declarations and callers | `beam-frame.inc`: 35; `clamp-render.inc`: 94, 129; `clamp-timing.inc`: 26; `clamp.inc`: 30; `contract-storage.inc`: 23; `display-ycc-frame.inc`: 34; `display-ybr-timing.inc`: 25, 57; `display-rgb-filter.inc`: 38, 98; `display-ybr-filter.inc`: 90, 91; `noise-frame-data.inc`: 23; `noise-frame.inc`: 32; `raster-mapping.inc`: 45, 65; `rf-frame.inc`: 42; `sys-bandlimit-filter.inc`: 75; `sys-yc-frame.inc`: 27; `timing-profiles.inc`: 59; `timing-presentation.inc`: 22, 24; `timing-raster-position.inc`: 22 | 24 |
| Forwarding shader callers | `display-cv.slang`: 141; `display-rgb-filter.slang`: 91, 92; `display-rgb-vga-filter.slang`: 96, 97; `display-ybr-filter.slang`: 106, 122; `display-yc-demod.slang`: 122; `display-ypbpr.slang`: 139, 140; `legacy-display-cv.slang`: 115, 240; `legacy-display-ybr-filter.slang`: 129, 130; `legacy-display-yc-demod.slang`: 147, 243; `legacy-display-yc-sharpen-amp.slang`: 114; `legacy-sys-bandlimit-cv.slang`: 91; `noise-txrx-dsp.slang`: 101, 124; `send-timing.slang`: 91; `sys-bandlimit-cv.slang`: 82, 102; `sys-bandlimit.slang`: 94; `sys-ybr.slang`: 115; `sys-yc-chroma-filter.slang`: 146; `sys-yc-luma-filter.slang`: 100 | 27 |

The shader caller at `display-ybr-filter.slang:122` uses the separately mapped
clamped half method; the other listed lines forward a width, decode canonical
components, or exactly promote binary32. Priorities for these interfaces are
unresolved except where a separate operation entry identifies one. The
general fallback, wider input domains, and unchanged consumers' arithmetic
still need implementation and acceptance evidence.

### Proposed profile-integer contract and audit

`p64_profile_carrier_ticks(mode)` returns a validity tag and an unsigned
two-limb exact integer tick count. Mode zero returns `357954500000`; a
disabled carrier returns zero; invalid modes return the invalid tag rather
than a fabricated valid value. `p64_profile_pixel_ratio(mode)` returns a tag
and unsigned integer components: **relative** for the reduced numerator and
denominator, **fixed** for the integer pixel clock in Hz, **legacy** for the
original `(-1, 1)` sentinel, and **invalid** for the original NaN result.
Relative components are bounded by `2^24` and fixed clocks by 500,000,000 Hz
under current generator validation. Future generated values outside a
representation's bound must use a wider exact fallback or fail generation,
not truncate.

Consumers must preserve the original decisions for all four tags. In
particular, the Famicom operand setup uses the fallback `fsc/fs` branch for
fixed, legacy and invalid ratios, rather than treating an invalid tag as a
new unconditional shader failure. Its relative components convert to
binary32 at the original point. The phase caller retains its fixed-clock
selection, receiver override validation and zero-carrier handling; its
subsequent arithmetic is not mapped by this lookup change.

The [lookup study](PSEUDO64_STAGE4_FIELD_PHASE.md#generated-carrier-and-ratio-components)
matches production and JSON for all catalog modes, mode zero and invalid
controls on the reference GPU. It uses the existing generated-profile
candidate with a test-only tagged adapter. The representation is a
concrete priority-3 provisional proposal for precomputed lookups. The
[priority re-audit](PSEUDO64_STAGE4_PRIORITY_LOOKUPS.md#analytical-screens)
excludes specific single-component methods; other representatives remain
deferred or not certified, and consumer integration is not accepted.

| Additional mapped occurrence | Source lines | Count |
| --- | --- | ---: |
| Carrier-tick generated lookup and declaration | `generate_timing_profiles.py`: 555-556, 561-562; `timing-profiles.inc`: 33 | 5 |
| Pixel-ratio generated lookup and declaration | `generate_timing_profiles.py`: 799-800, 804, 807-808; `timing-profiles.inc`: 60 | 6 |
| Ratio forwarding and fixed/relative decisions | `contract.inc`: 365, 367; `famicom-special.slang`: 109, 111 | 4 |

Details continue in [Pseudo-FP64 Stage 4: Phase API](PSEUDO64_STAGE4_PHASE_API.md).
