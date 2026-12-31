# Pseudo-FP64 Stage 4: Clamp and Generated Storage

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md).

## Frozen clamp disposition

The selected **priority-0 candidate, integrated and deemed accepted**,
uses direct FP32 arithmetic for the physical line start and each window
endpoint. For clock start `C`, positive nominal width `N`, binary32 sample
width `W` and clock endpoint `E`, the exploratory probe separately evaluated
`C * W`, division by `N`, `E * W`, division by `N`, their sum, and `ceil`.
It marked the intermediate calculations `precise`, then intersected the
result with the production raster range and data length. It did not use limbs.
Production uses this ordering; validate backend contraction rather than
assuming it is harmless. The separately tested priority-1 alternative combined `C + E`
before scaling; it is not the selected candidate.

The [clamp acceptance](PSEUDO64_ACCEPTANCE.md) is porch safety, not exact
binary64 endpoint or selected-sample identity. Windows must be nonempty for
valid supported cases, remain within the field and texture, and keep every
possible averaging tap out of the sync pulse and active video/border. Preserve
bypass and diagnostics. Exact prior guard endpoints are not required, but
their reduction must not compromise this safety. The previous synthetic
mode-zero reassociation example below does not establish a real-preset no-go.
AGC is outside this disposition, although it shares clamp implementation.

In an exploratory Vulkan compute probe on the NVIDIA RTX 4060 Ti, API 1.4.357,
580 distinct preset-derived mode, original-size, texture-size, frame/field and
pixel/working-domain states represented 41 shipped presets and documented
mode selections. All field lines yielded **167,386** windows: 34,324 pixel
and 133,062 working-rate. The probe used production profile state, horizontal
window generation, raster range and clipping, with zero rate for pixel-domain
clamp and 32 MHz for working-domain clamp. It compared each window with an
independently evaluated, separately rounded binary64 CPU reference. States
for presets using timing send were constructed through the local profile
path, not actual timing-texture transport.

For both direct FP32 and combined-clock controls, no window was empty where
the reference was valid, and no integer sample in a window left the modeled
safe region. Direct FP32 differed from the reference in **1,200** pixel and
**3,140** working windows; each endpoint differed by at most one sample.
It extended beyond the computed guarded interval in 1,200 pixel and 1,488
working windows. In this probe the minimum distance to an unguarded safe
boundary was 8 pixel samples and approximately 3.13 working samples. These
are observed minima, not guaranteed tolerances.

The safety check mapped sample index `i` to the idealized clock coordinate
`i * N / W - C`. Outside vertical sync it checked `[sync, min(active_left,
porch_end))`; during vertical sync it checked `[0, sync)`. The latter follows
the generated `h_sync != v_sync` pulse in
[`sys-sync-render.inc`](../../shaders/include/sys-sync-render.inc). This is
an idealized geometric check of all indices in each window, not a rendered
texture, filtered-waveform or timing-send test. The exploratory shader and
driver were temporary and are not retained as a regression fixture.

The former production limb path is not a suitable reference. For the shipped
[Mega 6](../../presetdata/input/arcade/m6.json) preset at 256x192, 50 Hz,
automatic mode 13 and zero-based line 3, the probe found the expected window
`[6331, 6469)` but production returned the empty `[6172, 1563)`. With width
`2057.010498046875`, nominal `3420` and start `10260`, the binary64 physical
start is `6171.031494140625`; `fp32x_scaled_limb` returned approximately
`1265.4127806903325`. Its 53-bit significand times 10260 needs 66 bits, but
`fp32x_limb_product` retains only 64 before normalization. The same probe
observed 132,134 invalid production working windows out of 133,062 valid
reference windows. This identifies a real arithmetic defect, not a count of
full rendered-preset failures; other defects may also exist.

The probe alone does not establish D3D numerics or full-domain safety.
The retained regression below adds timing-send evidence. The user deemed the
combined clamp evidence sufficient; broader preset and UI coverage, filtered
textures and full renders remain limitations rather than acceptance blockers.

### Retained timing-send clamp safety check

The [PCE regression](../../tests/test_vulkan_pseudo64_consumers.py) now checks
the production timing-send producer, timing reader and clamp routines for
shipped `consumer/pce-cv-send.json` modes 22 and 23. It reads back the
producer's 11 RGBA32F texels, repopulates them in a synthetic signal image,
and copies them on the GPU into a separate 11x1 timing texture. For 282x242
source, 1024x1024 textures, all 262/263 field lines, four frame/field
settings and tap counts 1, 16 and 32, a JSON-derived rational clock oracle
checked **12,600** current/previous-line windows and **205,800** selected
taps. All stayed in the physical safe region and field; the minimum observed
boundary margin was **2.130640 clocks**. The test also checks sampled chroma
output and bypass, invalid version and undersized-output diagnostics, and
verifies that a corrupted sync boundary is detected.

The focused Vulkan tests passed on the NVIDIA RTX 4060 Ti, API 1.4.357, with
validation layers enabled. This observed margin is not a universal bound.
The signal is synthetic, and this wrapper is not the unmodified clamp pass
or an uninterrupted production render. Alternating/exceptional rasters,
other presets and UI states, actual filtered textures and full rendering are
not exhaustively covered. D3D numerical verification is out of scope; D3D12
visual verification remains open.

## Bounded profile clamp-window candidate

The following is historical pre-extraction evidence for the limb experiment,
not the current production status or the selected priority-0 method. In
particular, the old passing comparisons must not be used to certify the
current production helper, and their synthetic windows do not establish the
present porch-safety contract.

The [FP64-free candidate](../../tests/experiments/shadercases/integration/pseudo64-clamp.inc)
computes the actual profile width and raster boundaries, separately rounds
each clock-to-sample multiplication and division, rounds the binary64 sum,
then applies `ceil` and intersects the line's sample range. It supports
nonnegative binary32 clock endpoints equal to zero or at least `2^-20` and
below `2^24`; the minimum is an experimental arithmetic bound in clocks, not
a video-frequency increment. Widths are bounded to `[1, 2^31]`, cumulative
clock positions and calculated sample boundaries must be below `2^24`, and
the profile and rate validation follows the [deskew candidate](PSEUDO64_STAGE4_LENGTH_DESKEW.md#bounded-physical-h-sync-deskew-candidate). Unsupported
inputs return an explicit failure, not a production error policy. Negative
endpoints, smaller nonzero endpoints, and larger results need separate
disposition for full clamp acceptance; this is deferred to post-migration.

The [production reference](../../tests/shadercases/integration/reference-profile-clamp.comp)
calls the real `clamp_sample_window`. The
[regression](../../tests/test_vulkan_pseudo64_consumers.py) compares 45,871
profile-derived records against it and an independently rounded rational
oracle on the NVIDIA RTX 4060 Ti, Vulkan API 1.4.357. All matched, including
fractional clocks, empty and reversed windows, intersected endpoints,
alternating and exceptional lines, both field parities, legacy mode, zero
fallback, 1 kHz and fractional-Hz rates. The seven input windows per case are
synthetic: they do not prove all windows generated by
`clamp_horizontal_window` are covered.

The paired [window-generation comparison](../../tests/shadercases/integration/reference-profile-clamp-reference.comp)
exercises the production `clamp_active_left`, `clamp_in_vertical_sync`,
`clamp_horizontal_window`, `raster_line_range`, and `clamp_sample_window`
helpers for both the selected line and its predecessor. Its experiment-only
candidate derives profile line clocks, constructs both horizontal windows,
clips each sample window to `data_length`, and applies the same pre-sample
validity predicate as `clamp_reference`. Across **52,424** records (8
clock-window/data-length variants for 6,553 unique profile/line cases), all
nine outputs matched production on the tested GPU. Cases include line
tracking on/off, both sync-measurement branches, and data lengths that clip
at the current line start. This covers clock-window generation and
pre-sample validity decisions, not subsequent random sample choice, tap
selection, texture reads, or output correction.

The [sampled consumer regression](../../tests/test_vulkan_pseudo64_consumers.py)
calls production `clamp_sample_components` on an RGBA32F image. Its FP64-free
candidate recreates two uniform four-sample line windows, deterministic
random selection, centered tap placement and texture reads; both paths apply
full, luma-only and chroma-only correction masks, and cover bypass and
invalid-state results. Eleven seeded records span indices, frame hashes and
tap counts 1, 2, 3, 4 and 8. All output channels matched bit-for-bit on the
tested Vulkan GPU. The image is 11 texels wide and the state is synthetic and
uniform. Profile-driven exceptional rasters and timing-texture input remain
open.

The separate arithmetic is observable. For legacy mode at 32 MHz, line 1,
nominal width 858 and window endpoint `0.09375`, the working width is
approximately 2033.7777777777778. The production calculation gives boundary
2035; combining the clock terms before multiplication and division gives
2034. This is a synthetic empty-window example, not an asserted normal
presentation artifact.

Experiment-only tests exercise bounded limb addition with ties, neighbors and
16,384 seeded random pairs, and clock scaling over 16,384 seeded draws and
edge cases. They compare with separately rounded rational arithmetic. The
candidate SPIR-V has no FP64. Each window can invoke up to five bounded
scaled-width operations and two additions with at most 56 alignment shifts
each; the current clamp procedure requests two windows. These are operation
bounds, not production-pass performance measurements. The candidate gates
binary32 subnormal endpoints and does not require subnormal arithmetic in the
documented range.

The [isolated compiler probe](../../tests/experiments/shadercases/integration/pseudo64-profile-clamp.slang)
passed stable and nightly Vulkan and Windows D3D12 in
`var/retroarch-test-logs/run-mdh87hm3`, `run-txe8o5d0`, `run-2n24unog`
and `run-_o95qkdj`, respectively. Nightly D3D12 used RSLC's direct
HLSL/tables path. Compilation does not establish D3D numerical execution.
Profile-driven sample selection and taps, `clamp_sample_components` over
profile-derived state, timing-texture transport, and the full preset have not
been validated by these results. Malformed descriptors and numerical
behavior on other GPUs are out of scope, not open validation tasks.

## Production storage disposition

The shared storage contract no longer invokes P64. Nominal width cancels the
ratio and returns the generated field-clock sum. Integral and half-integral
nominal-line fields split half the binary32 width and use the generated exact
doubled line count; the result is bounded to `2^24` samples. Other fields use
generated storage lengths for the fixed 32/16 MHz SD widths. The generator
validates that catalog clocks and fixed lengths fit the exact integer domain.
Invalid modes, heights or widths, over-bound lengths and unknown widths on
other field totals return NaN; arbitrary other widths are not certified.
Profile 0 and manual values finer than the UI step are outside scope.

The production Vulkan regression checks **260,104** records: 104 shipped VGA
mode/height/frame/field states, including 32 half-line states, at all 2,501
rates from 0 to 250 MHz. JSON-derived field clocks and separately rounded
binary64 arithmetic provide the independent length oracle; every length,
packed width and 2048/4096 square texture-fit decision matched. The storage
test shader contains no FP64. The 4096 checks cover those shipped fields, not
a new UXGA timing profile or full multi-scan pipeline.

Direct FP32 multiplication/division is not sufficient even when presentation
width fits on the tested GPU: mode 11, height 192, frame 0, field toggle 0 and 6.5 MHz produce
width 414.019104, a correct length of **108,474**, and direct FP32 **108,473**.
Across 130,052 distinct frame-parity/rate controls, direct FP32 differed
15,334 times, including 284 with width at most 2048; VGA fields in this set
have uniform nominal line clocks. This is a storage arithmetic and texture
width result, not a full rendered-preset certification.

The existing fixed-SD, exceptional-field, FrameH, noise/RF/YC and IQ tests
pass with the shared path. A fragment test also reads the real timing-send
record 9 and compares storage length and packed width with the JSON oracle
for progressive, interlaced and exceptional fields. Full render and
cross-backend acceptance remain open; the split method is not certified for
arbitrary binary32 widths or future nonuniform selectable-rate fields.

## Generated exceptional-field storage length candidate

The test-only [candidate](../../tests/shadercases/integration/pseudo64-profile-storage.comp)
feeds the stage 2 width limbs through the existing bounded ceiling-ratio
operation. It receives the independently derived field clock sum and nominal
line width for the selected JSON profile/field; it does not receive a
precomputed width or storage result. The
[test-only FP64 reference](../../tests/shadercases/integration/reference-profile-storage.comp)
uses the generated exact storage factors for field selection and independently
performs the binary64 product, division and ceiling. Production callers use
`contract_profile_storage_length`.

The paired Vulkan regression covers all generated profile modes at their
JSON-defined progressive/interlaced field heights, including valid half-line
heights, odd/even field parity and frame parity. The realized working-rate
domain for this regression is the 32 MHz SD working rate.
The candidate SPIR-V contains no FP64. It is bounded to the existing
`[1, 2^31]` width and below-`2^24` raster-result domain; invalid modes,
invalid heights and unrepresentable results return a sentinel. The former
profile-0 fallback has since been removed as out of scope. This covers the generated
storage-length arithmetic, but not field-rate arithmetic, presentation fitting,
texture transport or full preset allocation behavior.

### Adjusted-width storage audit

The updated [real-preset storage regression](../../tests/test_vulkan_pseudo64_consumers.py)
compares the production scalar-width storage interface and a binary64
reference against an independent JSON field-clock oracle using the
authoritative GPU-produced adjusted width. In the earlier 0-300 MHz menu
range, all 1,252 sampled cases matched,
covering fixed 16/32 MHz, zero rate, sampled VGA defaults and 50, 100, 200
and 300 MHz, with frame and field parity.

The [FP32 control](../../tests/experiments/shadercases/integration/adjusted-storage-audit.comp)
differs in 68 cases: 32 at zero, 24 at 200 MHz and 12 at 300 MHz. It matches
all 488 fixed-rate cases. For the 804 cases whose field-clock sum is an
integral multiple of nominal line clocks, the split-width integer-line
control matches all results, including 28 cases where direct FP32 differs.
It is a priority-1 candidate for that subset, not a proof over all supported
rates or fields. A generated fixed-rate storage lookup is a separate
priority-3 candidate; neither candidate is integrated or certified.

The regression now samples 250 MHz instead of the former 300 MHz limit.
Production and the independent reference still agree, and direct FP32 still
differs at 200 MHz for fields selected by shipped VGA presets. The shipped
presentation texture rejects that rate; this arithmetic control alone does
not demonstrate a reachable production storage failure.

The counts below refer to the former exact-rate width. They are historical
evidence and the old 300 MHz counterexample does not establish a requirement
under the adjusted contract.

### Real-preset storage priorities and production rounding fix

The [real-preset storage regression](../../tests/test_vulkan_pseudo64_consumers.py)
compares production with an independent JSON/binary64 oracle and an
[FP64-free GPU candidate](../../tests/experiments/shadercases/integration/pseudo64-real-storage.comp).
The candidate derives the selected geometry, width and field-clock sum on the
GPU. Its exact-width control matches the oracle and production for **1,252**
distinct records derived from the 41 shipped presets, documented modes and
source heights, and both frame and field parity. These include rates 0, 16 and
32 MHz, and the sampled VGA preset defaults and 50, 100, 200 and 300 MHz.
The experimental candidate rejects unsupported bounds; this does not define
production invalid-input behavior.

At zero rate, the working width is the nominal line-clock count. For the
tested modes, the field-clock sum is a positive integer below `2^24`: the
binary64 product of those two integers is exact and division by the nominal
width returns the field-clock sum exactly. Returning the GPU-generated sum
directly matches all **244** zero-rate records. This is subset evidence, not
a defined replacement for the shared storage operation or mode-zero legacy
storage. For fixed 16 and 32 MHz,
separately rounded binary32 multiplication, division and ceiling using the
exact width's high component match all **488** sampled records. This is also
subset evidence, not a contract method for arbitrary supported rates; the exact
width producer and its other consumers retain their own requirements.

The same direct-FP32 sequence does not generalize to VGA rates. For shipped
`computer/pckd863g.json`, mode 23, height 242 and 300 MHz, the oracle and
production yield **5,014,534** samples, while the control yields **5,014,535**.
The tested sequence also fails at some zero-rate inputs; the exact field-clock
identity above is a distinct calculation. This counterexample excludes the
tested direct sequence, not every smaller-priority VGA alternative.

This study exposed a production rounding bug on the RTX 4060 Ti: PSX mode 5,
height 240 and pixel-clock rate zero produced **897,488** instead of the
exact **897,487** samples. A separately evaluated precise FP64 quotient returned
897,487; the generated expression was reassociated during GPU compilation.
The [generator](../../scripts/generate_timing_profiles.py) now marks the storage
sample calculation `precise` before `ceil`, preserving the intended operation
order. The regression fails on the previous generated expression and passes
with the fix. In an additional GPU check, the last-line range and allocation
agreed for **516** sampled integer-field records; fractional terminal fields
and complete caller behavior were not covered by that check.
The [actual frameh state regression](../../tests/shadercases/integration/reference-frameh-storage.comp)
also checks field length and packed width for **460** distinct records derived
from the 41 shipped presets and both parities, including the PSX case above.
All match the JSON field-clock oracle and the corresponding packed widths;
the previous generated code also returned 897,488 in the actual frameh state.
This tests state construction, not a complete frameh render.

The candidate's compute and isolated fragment SPIR-V contain no FP64.
Stable/nightly Vulkan and Windows D3D12 candidate compilation passed in
`run-odejr16y`, `run-s7g52quz`, `run-6c6szjla` and `run-gc3ztqot`,
respectively, under `var/retroarch-test-logs`. The affected production pixel-noise
shader compiled with stable Vulkan and D3D12 in `run-u4bhksrm` and
`run-etr0dmc8`. Nightly Vulkan and D3D12 failed before reaching this change:
RSLC rejected the existing generated `dvec4` declaration in `run-4ca7b0v1`
and `run-g0ouvllg`. The actual frameh shader also passed stable Vulkan and
D3D12 in `run-kln74k6a` and `run-g5hz48t6`, while nightly failed on the same
declaration in `run-qegyl_ju` and `run-m40486o_`. These are compilation
tests, not D3D numerical execution.
