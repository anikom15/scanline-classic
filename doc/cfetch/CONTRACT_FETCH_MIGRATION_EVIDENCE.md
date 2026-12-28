# Contract Fetch Stage 3 Evidence

These are bounded results for the tested revisions, not family exit or current
full-suite evidence. The [plan](CONTRACT_FETCH_MIGRATION_PLAN.md) owns progress
and gates; the [baseline](CONTRACT_FETCH_BASELINE.md) records earlier evidence.

## Incremental RF render evidence

`display-cv-rf-iq` and `display-iq-filter` fetch CV working length from Timing
in fragment and derive packed geometry with `rf_frame_from_cv_length`;
`rf_filter_design` remains vertex-precomputed. The GPU
`test_iq_geometry_from_timing_texture` covers shared IQ geometry and fit
boundaries, and the migrated IQ noise consumer reuses that helper. Standalone
SFC presets for both display shaders compiled 2/2 on each of stable/nightly
Vulkan and stable/nightly D3D12 through `tests/harness/compile-retroarch.py`.
Full GPU-enabled unittest discovery previously passed (303 tests).

The dark RF outputs were caused by two independent migration mismatches:

1. `sys/rgb-yc-cv-iq.json` and `sys/rgb-ybr-cv-iq.json` contain DSP noise in
   `noise-cv` before CV-to-IQ and IQ noise in the later `noise-txrx` slot.
   Setup selection checked only `noise-txrx`, so it chose the bandlimit-only
   setup and `noise-txrx-dsp` rejected its missing noise precomputation. Both
   pipelines now select the combined system setup; the selector regression
   checks both noise slots.
2. After that fix, only PAL remained magenta at `noise-txrx-iq`. The consumer
   used half-rate timing width `S.x * 0.5` as its packed texture row width.
   That is the raster line width, not the IQ storage width. The IQ producer
   packs from IQ data length; the consumer now uses
   `rf_frame_from_cv_length(W.x, SourceSize, OutputSize, true, true)` for IQ
   length, packed width and allocation fit, and uses half-rate `S.x` only for
   raster positioning.

After rebuilding, both commands below passed the complete profile-specific
static-fixture matrices (automatic timing selection, 1920x1080 output):
MD `48/48`, SFC `64/64`, with no failed, skipped, timed-out or error cases.
Each command covered both D3D12 and Vulkan. Run logs and PNGs are retained in
`var/librashader-test-runs/run-fjbsitp3/` (MD) and
`var/librashader-test-runs/run-myn7dwuq/` (SFC).
Both production presets select `disp/crt-cv-sd.json`, which retains legacy
display and presentation nodes; the passing runs therefore do not establish
an end-to-end migrated CV display graph or a legacy comparison.

```powershell
$env:PATH = "C:\msys64\clang64\bin;C:\msys64\mingw64\bin;$env:PATH"
.\.venv\Scripts\python.exe build.py --lint-shaders --strict-structure
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_shader_compilation_presets.py" -v
$env:SCANLINE_VULKAN_TESTS = "1"
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_vulkan_timing_texture.py" -k test_iq_geometry_from_timing_texture -v
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --system md --preset professional\md-rf.slangp --driver d3d12 --driver vulkan
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --system sfc --preset professional\sfc_snes-rf.slangp --driver d3d12 --driver vulkan
```

The preset tests passed 10/10, the focused Vulkan IQ geometry/fit test passed,
and strict shader lint/build passed. These are production-route render checks,
not matched legacy comparisons or evidence for the other system, display and
presentation routes; Stage 3 and Stage 4 family gates remain open.

## PCE composite check and reflection regression

The send presets initially failed all six cases on both librashader backends
with `InvalidInputCount(1)`. Librashader validates exactly two vertex inputs;
the new display clamp and beam setup shaders declared only `Position`.
`send-display-clamp-setup` (pass 15) and `send-display-beam-setup` (pass 27)
were the failing PCE passes. The RGB clamp and VGA beam setup shaders had the
same incomplete interface. Each now forwards `TexCoord` to the fragment stage
and uses it to select the setup record.

Intermediate renders then exposed a separate graph-lifetime issue: placing
the 7x1 clamp setup after `input` made `clamp-y` inherit that setup allocation.
The clamp rejected the undersized output and rendered its magenta invalid-state
marker. The setup now precedes the image-producing prefilter; the prefilter and
input restore the image allocation before the clamp. A focused pipeline test
guards this ordering.

With the documented MSYS2 runtime DLL directories on `PATH`, the updated
source was rebuilt and both consumer/professional send presets were exercised
over the six PCE mode/size cases on D3D12 and Vulkan:

```powershell
$env:PATH = "C:\msys64\clang64\bin;C:\msys64\mingw64\bin;$env:PATH"
.\.venv\Scripts\python.exe build.py
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --system pce --preset consumer\pceav-send.slangp --compare-preset consumer\pceav.slangp --driver d3d12
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --system pce --preset consumer\pceav-send.slangp --driver vulkan
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --system pce --preset professional\pceav-send.slangp --compare-preset professional\pceav.slangp --driver d3d12
.\.venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --system pce --preset professional\pceav-send.slangp --driver vulkan
```

All rendering cases passed. Both D3D12 comparison runs passed all six matched
center-spot checks (threshold <= 1):

| Preset | 282x242 line262/line263 | 376x242 line262/line263 | 564x242 line262/line263 | Max |
| --- | ---: | ---: | ---: | ---: |
| Consumer | 0.035947 / 0.033142 | 0.034157 / 0.033091 | 0.034299 / 0.032868 | 0.035947 |
| Professional | 0.089052 / 0.088361 | 0.089286 / 0.082315 | 0.088456 / 0.081852 | 0.089286 |

Consumer comparison/render logs are in
`var/librashader-test-runs/run-8ujpes02/` and
`var/librashader-test-runs/run-qvcdijtj/`; professional logs are in
`var/librashader-test-runs/run-2u666smr/` and
`var/librashader-test-runs/run-w5g5njwf/`. This pilot does not close the
remaining applicable tests or broader Stage 4 gates.
