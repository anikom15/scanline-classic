# Pseudo-FP64 Stage 4: Width and Profile API

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md) and [code-change map](PSEUDO64_STAGE4_MAPPING.md).
Historical proposals; see [current status](FP32X_API_IMPLEMENTATION_PLAN.md).

### Width contract API

The `P64Width` and `p64_*` entries below describe historical/reference
contracts, not current production requirements. Software FP64 arithmetic,
including the former bounded and general fallbacks, is prohibited in
production; see the [current handoff](FP32X_API_IMPLEMENTATION_PLAN.md).
The scalar `sample_geometry` contract describes current production.

| Method or type | Contract |
| --- | --- |
| `P64Width` | Historical exact-width representation with two `uint` binary64 words, low word first; not a production fallback. |
| `p64_width_from_f32(x)` | Historical conversion from binary32 to `P64Width`; not a production requirement. |
| `sample_geometry(mode, working_mhz)` | Return the authoritative binary32 width and effective rate; fixed SD rates use generated geometry, and other rates use the separately rounded scalar contract. Invalid modes and finite intermediate overflow return NaNs. |
| `p64_profile_storage_length(mode, height, frame, field, width)` | Historical reference for binary64 storage arithmetic; production uses the scalar-width storage disposition. |

Generated exact pixel-clock lookup returns its rounded binary64 bits rather
than a shader `double`; its mode-zero and invalid-mode behavior remains
unchanged. Stage 2's bounded implementation and the general P64 storage
helper reproduced binary64 arithmetic with limbs. They remain historical
test references, not production fallbacks. Production storage uses the
[scalar-width contract](PSEUDO64_STAGE4_STORAGE_CLAMP.md#production-storage-disposition);
full caller-domain and cross-device acceptance remain open.

The earlier audit bounded catalog widths at 0, 0.001, 16, 32 and 300 MHz in
`[1, 19285]`; rate selection is monotone between positive endpoints for each
valid profile. That remains a conservative superset of the current VGA menu
maximum of 250 MHz. Other supported caller bounds and exceptional behavior
remain acceptance obligations; do not silently clamp wider inputs.
Preserve the device-observed subnormal rate selection or explicitly resolve
its supported semantics rather than assuming flush-to-zero.

The historical [stage 2 width study](PSEUDO64_STAGE2_REPORT.md#implementation-feedback)
matches 5,914 sampled producer cases and tests generated clock bits; the
[packing study](PSEUDO64_STAGE2_REPORT.md#additional-arithmetic-and-subnormal-investigation)
and [stage 3 decoder](PSEUDO64_STAGE3_REPORT.md#texture-and-consumer-evaluation)
provide bounded transport evidence. The 17,928-record
[frame-state comparison](PSEUDO64_STAGE4_FRAME_CONSUMERS.md#shipped-frame-state-callers)
tests composed width forwarding for noise, RF and Sys-YC. These justify a
viable width strategy and interface mapping, not full acceptance of every
consumer for the former exact-width contract. The former working-width producer's bounded limb candidate was
priority **6, provisional**, including its existing nominal fallback. The
[working-width resolution](PSEUDO64_STAGE4_PRIORITY_WIDTH.md#working-width-priority-resolution)
disposes named priority-0 through priority-5 controls, including a rejected
three-term compensated quotient and an unrounded rational that cannot meet
the binary64 output contract. Other split, compensated and integer
alternatives remain **Deferred**, and full acceptance is **Not certified**.
The [rate-adjusted width contract](PSEUDO64_STAGE4_PRIORITY_WIDTH.md#rate-adjusted-fp32-width-alternative)
now makes an FP32 width authoritative and adjusts the effective sample rate.
The current working and output geometry and versioned timing-send transport
are specified in the
[implementation plan](PSEUDO64_API_IMPLEMENTATION_PLAN.md#rate-adjusted-width-implementation).
The old three-component transport and its P64 helpers are removed.
Historical priority-6 generated-storage evidence is superseded by the
[production storage disposition](PSEUDO64_STAGE4_STORAGE_CLAMP.md#production-storage-disposition).
Preserve in-scope clamp and invalid-mode semantics.

### Width and length occurrence audit

The following is a historical occurrence inventory, not current line
locations or evidence of downstream acceptance. Former transport adapters
have since been removed; consult the implemented map for current status.

| Change | Source lines | Count |
| --- | --- | ---: |
| Width producer and uniform-length input interface | `contract.inc`: 48, 383, 385-388, 390, 419, 421-424, 426 | 13 |
| Exact clock lookup and declaration | `generate_timing_profiles.py`: 549-550, 553-554; `timing-profiles.inc`: 35 | 5 |
| Width transport and send interfaces | `frame-width-transport.inc`: 28, 33, 35, 39, 41; `timing-send.inc`: 44, 49, 54 | 8 |
| Generated width parameters | `generate_timing_profiles.py`: 688, 706, 749, 771 | 4 |
| Uniform and generated length arithmetic | `contract.inc`: 50; `generate_timing_profiles.py`: 700 | 2 |
| Forwarding declarations and callers | `beam-frame.inc`: 35; `clamp-render.inc`: 94, 129; `clamp-timing.inc`: 26; `clamp.inc`: 30; `contract-storage.inc`: 23; `display-ycc-frame.inc`: 34; `display-raster-timing.inc` (formerly `display-ybr-timing.inc`): 25, 57; `display-rgb-filter.inc`: 38, 98; `display-ybr-filter.inc`: 90, 91; `noise-frame-data.inc`: 23; `noise-frame.inc`: 32; `raster-mapping.inc`: 45, 65; `rf-frame.inc`: 42; `sys-bandlimit-filter.inc`: 75; `sys-yc-frame.inc`: 27; `timing-profiles.inc`: 59; `timing-presentation.inc`: 22, 24; `timing-raster-position.inc`: 22 | 24 |
| Forwarding shader callers | `display-cv.slang`: 141; `display-rgb-filter.slang`: 91, 92; `display-rgb-vga-filter.slang`: 96, 97; `display-ybr-filter.slang`: 106, 122; `display-yc-demod.slang`: 122; `display-ypbpr.slang`: 139, 140; `legacy-display-cv.slang`: 115, 240; `legacy-display-ybr-filter.slang`: 129, 130; `legacy-display-yc-demod.slang`: 147, 243; `legacy-display-yc-sharpen-amp.slang`: 114; `legacy-sys-bandlimit-cv.slang`: 91; `noise-txrx-dsp.slang`: 101, 124; `send-timing.slang`: 91; `sys-bandlimit-cv.slang`: 82, 102; `sys-bandlimit.slang`: 94; `sys-ybr.slang`: 115; `sys-yc-chroma-filter.slang`: 146; `sys-yc-luma-filter.slang`: 100 | 27 |

The shader caller at `display-ybr-filter.slang:122` uses the separately mapped
clamped half method; the other listed lines forward a width, decode canonical
components, or exactly promote binary32. Priorities for these interfaces are
unresolved except where a separate operation entry identifies one. Wider
input domains and consumers' arithmetic still need acceptance evidence;
the historical general FP64 fallback is prohibited in production.

### Proposed profile-integer contract and audit

`p64_profile_carrier_ticks(mode)` returns a validity tag and an unsigned
two-limb exact integer tick count. Mode zero returns `357954500000`; a
disabled carrier returns zero; invalid modes return the invalid tag rather
than a fabricated valid value. The generated `timing_profile_pixel_ratio_components(mode)`
returns a tag and unsigned 32-bit integer components: **relative** for the reduced numerator and
denominator, **fixed** for the integer pixel clock in Hz, **legacy** for the
original `(-1, 1)` sentinel, and **invalid** for the original NaN result.
The generator validates relative components as unsigned 32-bit values; the
Famicom SFC components are all at most 24 and convert exactly to binary32.
Future generated values outside the integer representation must use a wider
exact fallback or fail generation, not truncate.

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
concrete priority-3 implementation for precomputed lookups. The former P64
ratio wrapper was removed because it only padded the 32-bit components with
zero words. The
[priority re-audit](PSEUDO64_STAGE4_PRIORITY_LOOKUPS.md#analytical-screens)
excludes specific single-component methods; other representatives remain
deferred or not certified, and consumer integration is not accepted.

| Additional mapped occurrence | Source lines | Count |
| --- | --- | ---: |
| Carrier-tick generated lookup and declaration | `generate_timing_profiles.py`: 555-556, 561-562; `timing-profiles.inc`: 33 | 5 |
| Pixel-ratio generated lookup and declaration | `generate_timing_profiles.py`: 799-800, 804, 807-808; `timing-profiles.inc`: 60 | 6 |
| Ratio forwarding and fixed/relative decisions | `contract.inc`: 365, 367; `famicom-special.slang`: 109, 111 | 4 |

Details continue in [Pseudo-FP64 Stage 4: Phase API](PSEUDO64_STAGE4_PHASE_API.md).
