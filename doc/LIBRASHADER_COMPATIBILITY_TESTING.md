# Running the optional librashader check

The compilation harness supports `--backend retroarch` (the default),
`--backend librashader`, and `--backend both`. Librashader runs every supported
timing-profile size/mode pair for each selected preset and driver.

The check renders against a fixed test image and passes only when the CLI exits
successfully, writes a readable PNG at the requested dimensions, and its center
spot has mean luminance greater than 1% of the PNG color range. The spot is
the central 10% of the image width and height, measured as Rec. 709 luma in
sRGB with alpha ignored.
This catches a dark viewport even when the bezel is visible; it is not a
pixel-by-pixel visual comparison and can reject intentionally dark output.
The measured luminance is saved in the case log. Logs, rendered images, and
optional timing sidecars are retained under `var/librashader-test-runs/`.
The harness shows compact progress by default; use `--verbose` for individual
case identities and output paths. Failure diagnostics are always shown.
The harness requests a 1920x1080 (16:9) output viewport independently of the
input fixture's size. The pinned native Vulkan runtime fails on passes without
a uniform buffer, and its CLI mishandles resized output; see
[the evaluation report](LIBRASHADER_COMPATIBILITY.md).

The harness reads `TIMING_PROFILE` from each built preset. For standalone
shader-harness presets that do not declare it, it uses that selected system's
base profile, falling back to the generic profile. For each supported output
size/mode pair it passes the mode's nominal rate as `OriginalFPS`, derived from
the timing database's even/odd field rates for the progressive or interlaced
output mode, averaged and rounded to two decimal places. NTSC and PAL cases
set `TIMING_MODE`, `REGION_SELECT_525` and `REGION_SELECT_625` to 0 (auto).
PAL-M and PAL-N cases set `TIMING_MODE` to the mode's one-based position in the
profile and set the region selection from the profile's remap. It does not
provide `FrameTimeDelta`.

Static source fixtures can be placed at
`tests/share/pixmaps/<system>/<mode>_<width>x<height>.png`; for example,
`tests/share/pixmaps/md/ntsc_256x224.png`. The folder is that of the system
whose base profile matches the preset's `TIMING_PROFILE`, so generic presets
use `generic/` whichever system selects them. When a fixture is absent, the harness
uses the pinned submodule's `external/librashader/triangle.png`. It does not
generate images at runtime. To create static, mode-sized triangle fixtures
from that source, make ImageMagick's `magick` command available on `PATH`, then
run:

```powershell
python scripts/generate_librashader_pixmaps.py --dry-run
python scripts/generate_librashader_pixmaps.py
```

The script reads the timing-profile database and system base parameters, writes
Lanczos-resized images at the exact profile dimensions, and preserves existing
fixtures unless `--force` is specified. Use `--system md` to limit generation
to one system. The ImageMagick executable is discovered through `PATH`; its
installation path is not embedded in the script.

## Environment setup

1. Install ImageMagick and make its `magick` command available on `PATH`.
   It is required to read output PNGs and measure center spot luminance.

2. Initialize the pinned submodule if needed:

   ```powershell
   git submodule update --init external/librashader
   ```

3. Install the stable GNU Windows toolchain. Rust 1.88 or newer is required;
   the tested environment used Rust/Cargo 1.101.0:

   ```powershell
   rustup toolchain install stable-x86_64-pc-windows-gnu
   $env:RUSTUP_TOOLCHAIN = "stable-x86_64-pc-windows-gnu"
   rustup show active-toolchain
   ```

4. Use MSYS2 CLANG64 Clang/LLD and libc++. The tested setup installed the
   compiler package with:

   ```bash
   pacman -S --needed mingw-w64-clang-x86_64-clang
   ```

   The build below also uses the MINGW64 GCC `libgcc.a` and `libgcc_eh.a`
   support archives required by Rust's GNU target. It does not use MINGW64
   libc++ or enable the WGPU runtime. This is the tested Windows toolchain;
   other toolchains have not been verified.

5. In a PowerShell session, configure the linker and C++ runtime. Adjust the
   GCC version directory if MSYS2 has a different version installed, and
   adjust the MSYS2 root if it is not `C:\msys64`:

   ```powershell
   $env:PATH = "$HOME\.cargo\bin;C:\msys64\clang64\bin;$env:PATH"
   $env:CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER = "C:\msys64\clang64\bin\clang++.exe"
   $env:CC = "C:\msys64\clang64\bin\clang.exe"
   $env:CXX = "C:\msys64\clang64\bin\clang++.exe"
   $env:CXXSTDLIB = "c++"
   $env:RUSTFLAGS = "-C link-arg=-LC:\msys64\mingw64\lib\gcc\x86_64-w64-mingw32\16.2.0"
   ```

6. Build the pinned CLI without WGPU:

   ```powershell
   cargo build --locked --release --no-default-features --features "vulkan,d3d12,librashader/reflect-naga" --manifest-path external/librashader/Cargo.toml -p librashader-cli
   ```

   `reflect-naga` is needed because the CLI imports Naga reflection
   unconditionally; it does not enable the WGPU runtime. The D3D12 dependency
   downloads the static DXC archive during this build.

   On this GNU-target setup, the downloaded `machdxcompiler.lib` may not be
   recognized by the linker. If the build reports that it cannot find the
   native static library `machdxcompiler`, create the expected `.a` alias in
   the generated build output directories, then rerun the build:

   ```powershell
   $buildRoot = "external\librashader\target\release\build\mach-dxcompiler-rs"
   Get-ChildItem -LiteralPath $buildRoot -Directory | ForEach-Object {
       $out = Join-Path $_.FullName "out"
       $source = Join-Path $out "machdxcompiler.lib"
       if (Test-Path -LiteralPath $source) {
           Copy-Item -LiteralPath $source -Destination (Join-Path $out "libmachdxcompiler.a") -Force
       }
   }
   cargo build --locked --release --no-default-features --features "vulkan,d3d12,librashader/reflect-naga" --manifest-path external/librashader/Cargo.toml -p librashader-cli
   ```

7. Before running the harness, make the toolchain DLLs available to child
   processes:

   ```powershell
   $env:PATH = "C:\msys64\clang64\bin;C:\msys64\mingw64\bin;$env:PATH"
   ```

   Alternatively, configure these paths in your local VS Code workspace's
   Windows integrated-terminal environment and open a new terminal. Adjust
   the paths if MSYS2 is installed elsewhere.

   Native D3D12 runs require the Windows **Graphics Tools** optional feature:
   the CLI requests the D3D12 debug layer when creating its DXGI factory.
   Native Vulkan runs require the Vulkan loader and a working driver. Neither
   native backend requires the WGPU runtime.

## Running tests

Build the Scanline Classic presets first:

```powershell
python build.py
```

The portable configuration supplies the preset directory and system mappings.
Librashader-only mode does not read the local RetroArch configuration or require
RetroArch executables, driver configs, cores, or content. Without portable
system mappings, specify `--system`. For example, preview and then run the full
`md-rgb` preset through native librashader D3D12:

```powershell
python tests/harness/compile-retroarch.py --backend librashader --system md --preset consumer/md-rgb.slangp --driver d3d12 --dry-run
python tests/harness/compile-retroarch.py --backend librashader --system md --preset consumer/md-rgb.slangp --driver d3d12
```

The harness defaults to five concurrent timing/preset/driver cases on platforms
where private worker caches are supported. Set `--librashader-workers 1` for
serial execution or choose a lower positive limit for smaller-memory machines.
On MSYS/Cygwin the default is one worker because private cache isolation is not
supported; explicitly requesting multiple workers is rejected.
The limit is per harness invocation, independent of RetroArch release lanes and
unittest workers. In
`--backend both` mode, RetroArch finishes before librashader starts. Results
may be reported in a different order with multiple workers.

The pinned CLI's shared cache is not safe for concurrent processes: its
database is locked per process and may be removed on an open failure. With
multiple workers, each serial worker lane uses a separate temporary cache,
reused only within that invocation and removed on normal completion. These
caches begin cold; serial mode retains its existing shared-cache behavior.
An interrupted or forcibly terminated run may leave temporary cache directories
in its run directory. On Windows, the process guard requests child termination
but cannot yet guarantee that every owned child has exited before it returns;
verify this before removing a cache from an interrupted run. Use OS process
tools to check the processes belonging to that run; do not terminate unrelated
processes, and leave the cache in place if ownership or exit cannot be verified.
On Windows, the harness verifies that private profile settings redirect the
CLI's known folders before starting work; if they do not,
the run fails rather than sharing a cache. MSYS/Cygwin Python cannot currently
use multiple workers. An overridden CLI must use the pinned
version's cache conventions for this isolation to apply.

The worker limit is not machine-wide, and does not coordinate with separately
started compiler processes. Concurrent renders share GPU and system resources;
high counts can exhaust memory or cause timeouts. On the reference machine,
five workers were fastest in repeated runs of the selected Vulkan matrix; all
tested settings stayed below the profile's 8 GiB VRAM ceiling. This result is
specific to that matrix and remains preliminary because serial mode uses the
shared cache while parallel worker caches start cold. Do not extrapolate the
reference worker count to unprofiled hardware; use one worker when cache
isolation is unsupported and reduce the limit on smaller-memory GPUs. See
[the profile](test/TEST_PARALLELIZATION_PROFILE.md).

The selected 32-case SFC D3D12 matrix also passed at the five-worker default
without a worker override, with 4,499 MiB peak sampled device-wide VRAM. This
validates that matrix's default execution, not a D3D12 speedup over serial mode.

To compare a candidate preset with a reference, select one system and candidate,
then supply the reference preset path relative to `preset_dir`. To compare two
packages, point a portable config's `preset_dir` at a folder that contains
both, for example `candidate/` and `reference/`:

```powershell
python tests\harness\compile-retroarch.py --backend librashader --portable-config var\comparison\config.json --system pce --preset candidate/presets/consumer/pceav.slangp --compare-preset reference/presets/consumer/pceav.slangp --driver d3d12
```

Both presets must select the same timing profile. For every supported
size/mode, the harness renders both using the same input image, FPS, overrides,
driver and output dimensions. It records luminance but does not apply the
normal darkness check to these comparisons. It compares their central 10%
spots by averaging each encoded sRGB
channel, ignoring alpha, converting the two mean colors to CIELAB with D65,
and calculating CIEDE2000 with unit weights. A comparison passes at
**CIEDE2000 <= 1**; a greater value fails. The paired PNGs, logs and a JSON
sidecar containing the colors and unrounded result are retained in the run
directory. `--dry-run` previews the pairs.

This is a spot comparison, not a per-pixel or full-image difference: local
differences can cancel in the average, matching dark or blank outputs can
pass, and the fixed render does not prove temporal or mode-switch behavior.
`--compare-preset` requires the librashader
backend, exactly one `--preset` and `--system`, and cannot be combined with
`--intermediates`. Each candidate/reference pair and its comparison stays
within one worker; the two renders are not parallelized with each other.

Arcade General presets (`TIMING_PROFILE` 0, mapped to the `jamma` system) have no timing
catalog entry. Their cases are the fixtures in `tests/share/pixmaps/arcade/`, each rendered
with its own frame rate and `--aspect-ratio`; 320x224 also runs at 3:4 and 3:2.

For troubleshooting, add `--intermediates` to render the full chain and then
each progressively shorter prefix, keeping all earlier passes enabled:

```powershell
python tests/harness/compile-retroarch.py --backend librashader --system neogeo --preset arcade/neogeo.slangp --driver d3d12 --intermediates
```

Each timing case gets its own directory in the run directory, containing PNGs
and logs named by zero-based pass index and shader name, such as
`020-bezel.png`, `019-color.png`, and `001-frameh-fetch.png`. Indices distinguish
repeated shaders. `--dry-run` lists the stages without rendering. The full
render uses the original preset; shorter prefixes use retained copies beside
the outputs, with shader and texture paths resolved against the original preset.
The harness calculates each intermediate's dimensions from the actual input
PNG and the preset's source, original, absolute, and viewport scale settings.
Earlier framebuffer dimensions in each prefix are fixed to the sizes they
would have at the normal 1920x1080 viewport. The full chain remains 1920x1080.

These are diagnostic renders, not raw framebuffer captures: the last pass
renders into a PNG-compatible output rather than necessarily its original
format, and changing the render viewport can affect viewport-dependent shader
uniforms. For shorter prefixes, ImageMagick discards alpha without compositing
so the stored RGB is visible; sync data in alpha is not retained. Negative or
out-of-range values clipped by the PNG render cannot be recovered. Data-encoding
passes may not resemble a picture. The full chain keeps its alpha and the 1% spot-check verdict;
shorter prefixes record luminance but are not failed for darkness. Render or
image-reading errors still fail their individual stages. This mode currently
requires flat built presets, not `#reference` presets, and can be slow because
it runs once per stage and timing case. Stages for the same case remain serial;
only separate timing/preset/driver cases can overlap.

Use `--backend both --release stable` to include stable RetroArch in the run;
that mode requires normal local RetroArch configuration.

To exercise the texture-backed bezel and feedback standalone cases, generate
their harness presets and select them:

```powershell
python tests/harness/build-shader-presets.py --release stable --driver d3d12 --shader bezel.slang --shader phosphor-trichrome.slang
python tests/harness/compile-retroarch.py --backend librashader --portable-config .vscode/retroarch.shaders-stable-d3d12.json --system sfc --driver d3d12 --preset shaders/aaa-generic-bezel.slangp --preset shaders/aaa-generic-phosphor-trichrome.slangp
```

`--release` filters only the RetroArch runs; librashader uses the pinned CLI
for every supported timing-profile size/mode pair of each selected
driver/preset pair. `--driver`, `--system`, and `--preset` select cases for
both. `--system` also selects the static fixture subdirectory.
`--librashader-cli PATH` can override the default
`external/librashader/target/release/librashader-cli.exe` path. `--timings` adds
render and spot-check elapsed time to each candidate or stage sidecar. It does
not include worker queueing, cache setup, a reference render, or its comparison;
use end-to-end wall time when evaluating throughput.

The harness reports librashader render failures, dark center spots, and timeouts in the same
summary as RetroArch. Per-case logs and PNGs are saved in the run directory
printed by the harness. A successful render confirms shader compilation and
execution on that runtime; it does not assert pixel equivalence with RetroArch.
