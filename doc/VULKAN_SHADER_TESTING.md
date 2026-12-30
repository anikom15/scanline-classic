# Vulkan shader execution tests

These optional GPU tests execute production calculations and compare readback
with profile-derived expectations and independent references. Texture-backed
tests exercise selected timing producers and consumers; they do not establish
D3D numerical behavior. CPU-side compatibility checks are not GPU validation.

Install the Vulkan SDK and a C11 `gcc`; put `gcc`, `glslangValidator`, and
`spirv-val` on `PATH`. On Windows, set `VULKAN_SDK` to the SDK root if needed.
The physical GPU must support Vulkan compute and `shaderFloat64`. Set
`SCANLINE_VULKAN_TESTS=1` to request these tests; otherwise discovery skips
them. In PowerShell, apply the
[terminal setup](../CONTRIBUTING.md#windows-powershell), then set the SDK path
and run a test relevant to the change in the same process, for example:

```powershell
$env:VULKAN_SDK = 'C:\VulkanSDK\1.4.370.0' # Replace with the installed SDK.
$env:PATH = "$env:VULKAN_SDK\Bin;$env:PATH"
$env:SCANLINE_VULKAN_TESTS = '1'
& .\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_vulkan_pseudo64_width.py" -v
```

With `SCANLINE_VULKAN_TESTS=1`, the process-isolated runner defaults to six
workers, the lowest count within 5% of the fastest post-fix median; see the
[profile](test/TEST_PARALLELIZATION_PROFILE.md#follow-up-after-crash-detection-repair).
CPU-only runs default to three workers. Use
`scripts/run_unittests.py -j 1` for serial execution or `-j N` to override the
bound. The profile used an 8 GiB effective VRAM ceiling; lower the worker count
on smaller-memory GPUs and verify memory use on the target machine.

The runner automatically selects a GPU only when exactly one discrete or
integrated GPU is available. If there are multiple, set
`SCANLINE_VULKAN_DEVICE` to the physical-device index from
`vulkaninfo --summary`. A missing tool, unsupported device, or GPU error fails
a requested test rather than falling back to software. Generated timing
includes, preprocessed GLSL, SPIR-V, and native binaries are cached in
`var/vulkan-tests/`; compilation and readback do not use RetroArch.
Cache entries inherit that directory's permissions, so accounts sharing a
checkout can reuse them. If older entries fail with `PermissionError`, delete the
cache directory, from an account allowed to do so; it is rebuilt on demand.

For experimental FP32 raster-boundary and integer-limb timing comparisons
and isolated RetroArch probes, see
[the compatibility notes](RETROARCH_NIGHTLY_COMPATIBILITY.md#initial-gpu-prototype-uniform-raster-boundaries).
When the experiments require broader regression coverage, run
`python -m unittest discover -s tests -p "test_vulkan_pseudo64_*.py" -v` with
`SCANLINE_VULKAN_TESTS=1`. These experiments are not validated replacements
for FP64.
