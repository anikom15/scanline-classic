# Pseudo-FP64 Stage 4: Consumer Priority Resolutions

Part of the [priority audit](PSEUDO64_STAGE4_PRIORITY_AUDIT.md) and [Stage 4 report](PSEUDO64_STAGE4_REPORT.md).

## PC Engine timing-send fit resolution

The only production caller of `display_ybr_presentation_fits` is the
send-based YBR filter used by the consumer and professional PC Engine send
presets. Their intended modes 22 and 23 have uniform 1,365-clock lines, no
exceptions, a fixed 32 MHz working rate and field heights 262 or 263. The
proof below addresses those intended modes, not all selectable settings.
The fixed output texture is 2048 by 512; arbitrary descriptors are not part
of this caller's domain.

| Priority and selected representative | Disposition |
|---|---|
| 0: demote the fit calculation to binary32, retaining multiply/divide order | **Implemented in production:** the [uniform FP32 experiment](../../tests/experiments/shadercases/integration/pseudo64-send-presentation.inc) established the candidate for the intended PC Engine domain. Production now uses FP32 width scaling for all modes; the large-field nominal-raster scan remains separately P64. The Vulkan send-preset and [profile controls](#timing-send-fp32-profile-controls) pass; general equivalence and production RetroArch compiler validation remain open. |

Both modes yield the same positive production output width
`0x1.fc71cb57a7affp+9` (approximately `1016.889018017653`); the
minimum-width clamp is inactive. Halving its positive normal binary32 high
component is exact and commutes with rounding the half-width to binary32.
The FP64 reference separately multiplies and divides by 1,365; its resulting
width has the same displayed hexadecimal value and ceiling 1,017. In
binary32 the result is `1016.8890380859375`, also with ceiling 1,017.
Independently, the exact width is more than 0.1109 below the next integer,
whereas the combined binary32 input, multiplication and division rounding
error is less than 0.00011. Thus the integer requirement cannot change.

The positive guards succeed and `ceil(height) * 1365 <= 263 * 1365 < 2^24`,
so the reference always takes its uniform maximum-line path. Height and
texture comparisons use the same binary32 values in both implementations;
therefore their decisions agree throughout the intended caller domain,
including all frame/field states. Both actual preset textures fit. The
candidate does not replace the width producer or certify arbitrary
descriptors or filter arithmetic. Production uses the priority-0 binary32
scaling path without a mode exception. Focused Vulkan send-preset texture-state
tests pass; production RetroArch compiler validation remains open.

## PC Engine timing-send output length resolution

The only caller of `display_ybr_output_length` is the same PC Engine
send filter and has the [uniform caller domain](#pc-engine-timing-send-fit-resolution)
described above. Its output is a binary32 integer length, not an exact
binary64 width. The reference forms `height * nominal` in binary64, then
separately rounds the width product and division, applies `ceil`, converts
to binary32, and clamps to at least one.

| Priority and selected representative | Disposition |
|---|---|
| 0: demote clock-count, product and division to binary32 in the same order | **Implemented in production:** the output-length function uses `precise` binary32 intermediates for uniform and nonuniform descriptors without a mode exception. The [GPU regression](../../tests/test_vulkan_pseudo64_consumers.py) confirms output bits for the intended send presets and the profile controls below. |

For heights 262 and 263, `height * 1365` is respectively 357630 and 358995,
both exact binary32 integers. Using output width
`0x1.fc71cb57a7affp+9`, the separately rounded binary64 reference yields
approximately 266424.9227206251 and 267441.81173864275 before ceiling.
Their distances to the next integer are over 0.077 and 0.188, respectively.
The binary32 candidate yields 266424.90625 and 267441.8125.

The half-width input rounding error is at most `2^-15`; multiplying it by
at most 263 contributes less than 0.0081 to the final quotient. The
binary32 width-product rounding contributes at most `16 / 1365 < 0.0118`,
and the final division rounding at most `1/64 = 0.015625`. The total error
is therefore below 0.036, smaller than either integer-boundary margin;
binary64 reference rounding is negligible at these magnitudes. Both paths
thus ceil to 266425 or 267442, exactly representable in binary32, and the
minimum clamp is inactive. The descriptor is uniform and fixed by the
intended modes, so this covers all their frame/field states. No
lower-numbered priority exists; general descriptor and downstream filter
behavior are separate from this result. The production RetroArch compiler
matrix for this function remains open; the candidate's earlier isolated
compiler results do not substitute for it.

## Timing-send FP32 profile controls

The [Vulkan regressions](../../tests/test_vulkan_pseudo64_consumers.py) compare
the production FP32 output length against an independently rounded
profile-storage oracle for **244** profile-derived field states covering all
23 generated modes, fixed 32/16 MHz rates and both frame/field settings.
They compare production fit and an independent P64 fit control against the
profile oracle at both sides of each texture-width boundary (**488**
decisions). Separate descriptor tests exercise uniform, alternating and
exceptional lines. The PC Engine full-filter and texture-state regressions
also pass. These other profiles are arithmetic controls, not additional
shipped timing-send presets; the complete caller, device and compiler
domains remain **Not certified**.

The new FP32 contract intentionally does not promise binary64 equivalence for
arbitrary widths. For example, with height 262, nominal width 1,365 and width
`1 + 2^-30`, the old extended-precision length is 263 while narrowing the
width to binary32 gives 262. This synthetic control is not a real-preset
no-go. The generated-profile storage and mode-zero uniform-length operations
retain their separately documented counterexamples and priorities.

## Famicom carrier-per-clock resolution

The packaged Famicom shader's defined evaluation domain is SFC modes 1-4.
Their JSON subcarriers are positive and their pixel-clock multipliers are
`6/1`, `24/5`, `6/1`, `6/1`. Thus the actual vertex branch supplies the
exact binary32 integer pairs `(1, 6)` or `(5, 24)`, and the fragment's
binary64 division has only two results, independent of phase, frame, field
and pixel. The selected contract returns the original rounded binary64
carrier operand as two integer words; it does not by itself resolve the
subsequent phase calculation.

| Priority and selected representative | Disposition |
|---|---|
| 0: directly demote the fragment division to one binary32 carrier | **Rejected empirically:** on the reference GPU, SFC PAL mode 2, source height 224, frame/field 0, UI phase offset -180 degrees and active sample 24805, the original phase gate is 0 and the binary32-carrier control gives 11. The control retains the production phase and gate functions. |
| 1: cancel the clock ratio to `1/6` or `5/24` and store the result in one binary32, with optional power-of-two scaling | **Excluded analytically:** the already rounded binary64 results each have a 53-bit odd significand; scaling cannot make either representable with 24 bits. Cancelling to an unrounded exact rational is not the selected binary64-operand contract: at active sample 24805 its rounded product differs by one binary64 ULP from multiplying the rounded carrier, for both ratios. Other phase-specific algorithms are not excluded. |
| 2: retain the modulo-one carrier or a power-of-two-normalized carrier in one binary32 | **Excluded analytically:** both carriers lie strictly between zero and one, so modulo one changes neither; power-of-two scaling preserves their 53-bit significands. This excludes these single-component carrier representatives, not multi-component residues or downstream phase reductions. |
| 3: select precomputed low/high words for the rounded carrier | **Viable candidate:** the [carrier lookup regression](PSEUDO64_STAGE4_FIELD_LOOKUPS.md#famicom-carrier-lookup) compares the actual GPU operand and the experimental lookup against the JSON-derived division for all four modes. The same lookup feeds the existing Famicom phase candidate and has an isolated compiler matrix. |

The binary64 encodings are `0x3fc5555555555555` for `1/6` and
`0x3fcaaaaaaaaaaaab` for `5/24`; both are positive and nonzero, so the
production monochrome branch is not taken in this domain. The finite lookup
comparison covers all possible carrier values, not all subsequent phase or
waveform outputs. Future timing-profile changes require regenerating and
revalidating the lookup.

## Subframe field-rate resolution

The generated-profile result depends only on mode, scan selection, field
parity and subframe count: the catalog supplies fixed binary64 pixel clocks
and integral field-clock counts. RetroArch's supported shader-subframe
setting is 1-16. Source height selects the generated scan branch; frame
parity and `FIELD_ODD` select the field. Thus the current catalog has 46
distinct `(mode, field clocks)` pairs and 736 corresponding output values.
Mode zero retains its existing binary32 `legacy_field_rate * subframes`
branch; a legacy field rate is not reduced to a catalog constant.

| Priority and selected representative | Disposition |
|---|---|
| 0: directly demote the division and multiply to binary32 | **Rejected empirically:** the [GPU control](PSEUDO64_STAGE4_FIELD_PHASE.md#field-rate-and-famicom-carrier-probes) disagrees in 306 of 976 documented cases. |
| 1: multiply the binary32 pixel clock by subframes before division | **Rejected empirically:** this rearrangement disagrees in 292 of those cases. This does not exclude every algebraic method. |
| 2: return only the field rate's untagged modulo-one residue | **Excluded analytically:** canonical PAL mode 8 at height 288 produces exactly 50 Hz for one subframe and 100 Hz for two; both residues are zero. The [GPU lookup regression](PSEUDO64_STAGE4_FIELD_LOOKUPS.md#precomputed-subframe-field-rate) checks both results. A tagged or mode-aware reconstruction is a different method. |
| 3: precompute each separately rounded binary32 result and select by generated field state | **Implemented in production:** `generate_timing_profiles.py` emits the table lookup in `p64-profile-data.inc`, and `p64_subframe_field_rate` selects it for integral catalog field clocks and subframes 1-16. The original binary32 mode-zero operation and general P64 fallback outside the table domain remain. The JSON-derived [lookup experiment](../../tests/experiments/shadercases/integration/pseudo64-field-rate-lookup.comp) and GPU comparisons cover every current catalog combination; evidence is documented in [field-rate results](PSEUDO64_STAGE4_FIELD_LOOKUPS.md#precomputed-subframe-field-rate). |

The table generator rounds the pixel clock to binary64, then separately
rounds the division and multiplication before converting to binary32, as
the production expression does. The 736 table words occupy 2,944 bytes
before compiler transformations. Scan and parity selection use the same
threshold and parity rules as production, so enumerating both field
parities, every distinct field-clock count and all supported subframe
counts covers their runtime combinations; frame count affects only parity.
Changing the catalog or supported subframe range requires regenerating and
revalidating the table. GPU tests compare production with the independent
oracle over all catalog field states and subframe counts, including counts
outside 1-16 through the P64 fallback. The table does not alter the sampled
mode-zero binary32 branch. Texture transport, complete passes and D3D12
numerical execution remain separate from this operation.

## Mode-zero uniform-length resolution

Every current `contract_data_length` caller passes its result, sometimes
through an additional `ceil`, only as the legacy argument to
`contract_profile_storage_length`. Generated modes ignore that argument;
mode zero returns its binary32 ceiling. Mode-zero callers use the nominal
858-clock width, a `contract_working_frame_width` result, or the latter's
clamped half-width, with field height `59.94f`. The packaged VGA rate range
is 0-300 MHz; zero selects the nominal width. Fixed SD rates lie within that
range. This is a caller-specific replacement, not a general
`contract_data_length(width, height)` implementation.

| Priority and selected representative | Disposition |
|---|---|
| 0: narrow the width and multiply directly in binary32 | **Rejected empirically:** the packaged VGA mode-zero control at rate bits `0x4171e85c` returns 57,597 rather than 57,598. |
| 1: take `ceil(width)` before multiplying by height | **Excluded analytically:** for that same input, width is approximately `960.9109351111111`; `ceil(ceil(width) * 59.94f)` is 57,603 rather than 57,598. This does not exclude other algebraic transformations. |
| 2: retain only the fractional width | **Excluded analytically:** rates 13.5 and 27 MHz produce widths 858 and 1716, both with zero fractional part, but require 51,429 and 102,858 samples. Tagged or otherwise reconstructed offsets are different methods. |
| 3: precompute one length per mode | **Inapplicable:** the packaged mode-zero VGA rate is variable, and the two valid rates above yield different lengths. Rate-indexed tables and split representations are not excluded. |
| 4: recover the binary32 product's FMA residual, then collapse the sum back to one binary32 before ceiling | **Excluded analytically:** rounding the exact high-plus-residual product back to one binary32 reproduces its original rounded high product, so it retains the priority-0 counterexample. An expansion retained through the final decision is a different method. |
| 5: evaluate the bounded exact fixed-point ratio, then apply ceiling and the one-sample clamp | **Viable candidate:** the [integer experiment](../../tests/experiments/shadercases/integration/pseudo64-modezero-length.inc) and [rounding proof](PSEUDO64_STAGE4_LENGTH_DESKEW.md#mode-zero-fixed-point-uniform-length) cover the stated rate and width domain. It takes the originating rate and half-width flag; the production fallback must forward those inputs. |

This replaces a computation whose generated-mode result is unused, rather
than asserting that arbitrary widths and heights are supported. The selected
priority-0 through priority-4 representatives are disposed only as stated;
other compensation or precomputation methods remain optional alternatives.
Generated storage, rate transport and full-pass acceptance are separate.

