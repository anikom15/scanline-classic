# Librashader compatibility evaluation

**Status: optional harness check available; not a required CI gate.** This
evaluation was performed on 2026-12-26.
The existing `external/librashader` submodule is pinned at
`9d0116f86aadb866b0275b19a9fe48ee29b165e7` (crate/CLI version 0.12.1).
For environment setup and harness usage, see
[the testing guide](LIBRASHADER_COMPATIBILITY_TESTING.md).

## Licensing and test path

The librashader crates declare `MPL-2.0 OR GPL-3.0-only`; review the chosen
license and notices before redistributing the CLI or library. The source is
already present as a submodule.

The CLI's `render --runtime vulkan` and `render --runtime d3d12` paths create a
runtime filter chain and graphics pipelines. These are the relevant backend
compilation checks. `transpile` only translates a source shader to an output
format and is not evidence of driver compilation. The CLI also has a `wgpu`
runtime; setting `WGPU_BACKEND` can select Vulkan or DX12, but this is a
different runtime from librashader's native Vulkan and D3D12 runtimes.

## Build prerequisites observed

- Rust stable 1.88 or newer is the documented minimum; the tested installation
  was Rust/Cargo 1.101.0 targeting `x86_64-pc-windows-gnu`.
- The native CLI build used MSYS2 CLANG64 Clang/LLD 23.1.8 and libc++. Installing
  `mingw-w64-clang-x86_64-clang` pulled 15 packages (191.06 MiB download,
  904.91 MiB installed). The MINGW64 libc++ package was neither installed nor
  used.
- The Rust GNU target still needs GCC support archives. The link used only
  MINGW64's `libgcc.a` and `libgcc_eh.a` directory alongside the CLANG64
  compiler; C++ linkage was set to `c++` (`CXXSTDLIB=c++`) to avoid the
  `cc` crate's default `stdc++`.
- The D3D12 feature downloads and extracts the prebuilt DXC archive using
  `curl` and `tar`. Its `machdxcompiler.lib` filename was not recognized by
  the GNU linker, so a temporary `libmachdxcompiler.a` alias was needed in
  the generated build output directory.
- The successful CLI build omitted the WGPU runtime. The CLI imports Naga
  reflection unconditionally, so `librashader/reflect-naga` must be enabled
  directly when building without the CLI's WGPU feature.
- At runtime, adding both `C:\msys64\clang64\bin` and
  `C:\msys64\mingw64\bin` to `PATH` allowed the CLI to find its toolchain
  runtime DLLs. Without those paths the executable exited with Windows
  status `0xC0000135`.
- The Vulkan CLI build did not need a Vulkan SDK. Running Vulkan needs the
  Vulkan loader and a working GPU driver; this machine had Vulkan 1.4.370 and
  an NVIDIA GeForce RTX 4060 Ti (driver 621.47).
- The CLI requests `DXGI_CREATE_FACTORY_DEBUG` unconditionally for D3D12.
  Windows Graphics Tools installed `C:\Windows\System32\d3d12sdklayers.dll`,
  which allowed the unmodified CLI to create its DXGI factory and render.

The native-only build that succeeded was:

```powershell
$env:PATH = "$HOME\.cargo\bin;C:\msys64\clang64\bin;$env:PATH"
$env:CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER = "C:\msys64\clang64\bin\clang++.exe"
$env:CC = "C:\msys64\clang64\bin\clang.exe"
$env:CXX = "C:\msys64\clang64\bin\clang++.exe"
$env:CXXSTDLIB = "c++"
$env:RUSTFLAGS = "-C link-arg=-LC:\msys64\mingw64\lib\gcc\x86_64-w64-mingw32\16.2.0"
cargo build --locked --release --no-default-features --features "vulkan,d3d12,librashader/reflect-naga" --manifest-path external/librashader/Cargo.toml -p librashader-cli
```

The initial MINGW64-linker attempt mixed `libstdc++` with UCRT libc++ and
failed with duplicate C++ definitions and unresolved CRT symbols. Using the
CLANG64 linker/runtime, the `c++` standard library, and the Rust target's GCC
support archives resolved the link; the command above completed successfully.

## Bounded proof of concept

The CLI was built from the pinned submodule with its Vulkan and WGPU features:

```powershell
cargo build --locked --release --no-default-features --features "vulkan,wgpu" --manifest-path external/librashader/Cargo.toml -p librashader-cli
```

This build succeeded in 33.05 seconds; `librashader-cli --version` reported
`0.12.1`. The input image was `external/librashader/triangle.png`; the full
preset was built under `out/presets`, and the standalone presets were generated
with `tests/harness/build-shader-presets.py`. The selected standalone cases were
`bezel.slang` (BORDER texture) and `phosphor-trichrome.slang` (feedback).

The generated presets and representative render invocations were:

```powershell
python tests/harness/build-shader-presets.py --release nightly --driver vulkan --shader bezel.slang --shader phosphor-trichrome.slang
python tests/harness/build-shader-presets.py --release stable --driver d3d12 --shader bezel.slang --shader phosphor-trichrome.slang

$cli = ".\external\librashader\target\release\librashader-cli.exe"
& $cli render --preset ".\out\presets\consumer\sfc_snes.slangp" --image ".\external\librashader\triangle.png" --out ".\var\librashader-poc\full-sfc.png" --runtime vulkan --frame 0
& $cli render --preset ".\var\shader-compilation\nightly-vulkan\presets\shaders\aaa-generic-bezel.slangp" --image ".\external\librashader\triangle.png" --out ".\var\librashader-poc\bezel.png" --runtime vulkan --frame 0
& $cli render --preset ".\var\shader-compilation\nightly-vulkan\presets\shaders\aaa-generic-phosphor-trichrome.slangp" --image ".\external\librashader\triangle.png" --out ".\var\librashader-poc\phosphor.png" --runtime vulkan --frame 1

$env:WGPU_BACKEND = "dx12"
& $cli render --preset ".\out\presets\consumer\md-rgb.slangp" --image ".\external\librashader\triangle.png" --out ".\var\librashader-poc\full-md-rgb-dx12.png" --runtime wgpu --frame 1
& $cli render --preset ".\var\shader-compilation\stable-d3d12\presets\shaders\aaa-generic-bezel.slangp" --image ".\external\librashader\triangle.png" --out ".\var\librashader-poc\bezel-dx12.png" --runtime wgpu --frame 0
& $cli render --preset ".\var\shader-compilation\stable-d3d12\presets\shaders\aaa-generic-phosphor-trichrome.slangp" --image ".\external\librashader\triangle.png" --out ".\var\librashader-poc\phosphor-dx12.png" --runtime wgpu --frame 1
```

Each render was run under a Python subprocess timeout (60-180 seconds).

| Path and case | Result | Elapsed |
| --- | --- | ---: |
| Native Vulkan, `consumer/sfc_snes.slangp` | Exit 1: `could not allocate gpu memory: Invalid AllocationCreateDesc`; no output image | 1.55 s |
| Native Vulkan, standalone bezel/texture | Same GPU allocation error; no output image | 0.25 s |
| Native Vulkan, standalone phosphor/feedback | Same GPU allocation error; no output image | 0.27 s |
| Native D3D12, `consumer/md-rgb.slangp` | Pass with unmodified CLI; output image written | 7.63 s |
| Native D3D12, standalone bezel/texture | Pass with unmodified CLI; output image written | 0.38 s |
| Native D3D12, standalone phosphor/feedback | Pass with unmodified CLI; output image written | 0.34 s |
| WGPU Vulkan, stable standalone bezel/texture | Pass; output image written | 0.47 s |
| WGPU DX12, stable standalone bezel/texture | Pass; output image written | 0.50 s |
| WGPU DX12, full `consumer/md-rgb.slangp` | Exit 1: Naga rejects a fragment interface array type (`[12]`) | 1.05 s |
| WGPU DX12, stable standalone phosphor/feedback | Exit 1: Naga reports `UnsupportedRelationalFunction(IsInf)` | 0.41 s |

After installing Windows Graphics Tools, the native D3D12 render commands
passed using the unmodified CLI:

```powershell
$env:PATH = "C:\msys64\clang64\bin;C:\msys64\mingw64\bin;$env:PATH"
$cli = ".\external\librashader\target\release\librashader-cli.exe"
& $cli render --preset ".\out\presets\consumer\md-rgb.slangp" --image ".\external\librashader\triangle.png" --out ".\var\librashader-poc\native-d3d12-unmodified\full-md-rgb.png" --runtime d3d12 --frame 1
& $cli render --preset ".\var\shader-compilation\stable-d3d12\presets\shaders\aaa-generic-bezel.slangp" --image ".\external\librashader\triangle.png" --out ".\var\librashader-poc\native-d3d12-unmodified\bezel-texture.png" --runtime d3d12 --frame 0
& $cli render --preset ".\var\shader-compilation\stable-d3d12\presets\shaders\aaa-generic-phosphor-trichrome.slangp" --image ".\external\librashader\triangle.png" --out ".\var\librashader-poc\native-d3d12-unmodified\phosphor-feedback.png" --runtime d3d12 --frame 1
```

The D3D12 debug-layer DLL was absent during the first attempt, so the
unmodified CLI returned `0x887A0001`. After Windows Graphics Tools was
installed, the DLL was present and all three cases passed without modifying
the pinned submodule.

The WGPU runs are supplemental only. They show that a simple texture-backed
standalone preset can render on both WGPU backends, but do not validate
librashader's native Vulkan or D3D12 runtime. The full preset and feedback
failures are unsupported features in the WGPU/Naga path, not RetroArch results.
WGPU runtime compilation is deferred and is not a requirement for this
evaluation.

A deliberately invalid fragment shader containing an undeclared identifier
failed visibly in 0.22 seconds with a glslang `undeclared identifier` error.
The temporary invalid preset was rendered with:

```powershell
& $cli render --preset ".\var\librashader-poc\invalid-shader.slangp" --image ".\external\librashader\triangle.png" --out ".\var\librashader-poc\invalid.png" --runtime vulkan
```

This verifies frontend failure reporting, not detection of a driver-only
compilation failure.

## RetroArch D3D12 baseline and decision

The existing compiler harness passed all three matching stable D3D12 cases:

```powershell
python tests/harness/compile-retroarch.py --system md --preset consumer/md-rgb.slangp --release stable --driver d3d12 --timings
python tests/harness/compile-retroarch.py --portable-config .vscode/retroarch.shaders-stable-d3d12.json --system sfc --release stable --driver d3d12 --preset shaders/aaa-generic-bezel.slangp --preset shaders/aaa-generic-phosphor-trichrome.slangp --timings
```

The harness reported `PASS` for the full preset, the texture-backed standalone,
and the feedback standalone. Native librashader D3D12 also produced PNGs for
all three cases, so the selected cases have no smoke-test pass/fail difference.
The harness is a compilation smoke test through RetroArch's audio-start marker,
not a visual correctness test; the generated PNGs were not compared
pixel-by-pixel. The
historical WGPU failures above are separate from this native-runtime result.
The upstream `triangle_d3d12_hdr` test was also attempted, but its pinned
checkout does not contain the referenced `test/shaders_slang/hdr/hdr.slangp`
fixture, so that test could not run.

The shared compiler harness offers a `--backend` selector for RetroArch,
librashader, or both; the default RetroArch matrix is unchanged. An earlier
end-to-end stable D3D12 run of
`consumer/md-rgb.slangp` through both compilers passed (`PASS=2`). See the
[testing guide](LIBRASHADER_COMPATIBILITY_TESTING.md) for setup and commands.

After expanding librashader coverage to every MD timing-profile size/mode pair,
the stable D3D12 harness run passed all 24 librashader renders and its one
RetroArch baseline (`PASS=25`, no failures). The CLI runtime DLL paths were
added to `PATH` as described in the testing guide. This supersedes the earlier
single-case `PASS=2` run for matrix coverage; it remains a smoke test rather
than a visual comparison. These historical passes predate the center-spot check.

With the center-spot check enabled, a native D3D12 run of
`arcade/neogeo.slangp` failed all three timing modes (MVS, AES, and AES PAL).
Each output had mean center luma of approximately 0.038%, below both the
then-required 10% and the current 1%; the MVS input fixture's center luma was approximately 26.79%. The CLI
exited successfully in each case. This identifies a reproducible dark output,
not its cause:

```powershell
python tests/harness/compile-retroarch.py --backend librashader --system neogeo --preset arcade/neogeo.slangp --driver d3d12
```

With native-size intermediate diagnostics, the Neo Geo MVS `frameh` PNG
contains visible data, while the subsequent `legacy-sys-sync` PNG is all zero
in RGBA; both are 2048x2048 and use frame 1. These are final-target diagnostic
renders, not raw floating-point framebuffer captures, so this observation does
not by itself identify where or why the signal is lost.

## Open visual and Vulkan issues

- A librashader output was reported to have a black screen viewport while its
  bezel remained visible. The Neo Geo center-spot failures above provide a
  reproducible dark output, but the root cause has not been established.
  Investigate the signal through the intermediate passes and verify the actual
  picture, rather than treating PNG creation as visual success.
- Native Vulkan CLI renders failed during GPU allocation with
  `Invalid AllocationCreateDesc`. Separately, its render path uses the input
  size for its viewport and transfer image even when a different output size is
  requested. Investigate the allocation failure, then verify or fix resized
  output handling before relying on Vulkan output.

The harness now requests a 1920x1080 viewport for librashader renders. Earlier
results above used the input image size as the output size; changing the
viewport has not established the cause of the reported black picture.

**Decision: keep the optional check out of the default/required test gate.**
Native D3D12 produces PNGs for the selected cases, but the reported black
viewport and native Vulkan allocation failure remain unresolved. Resolve those
issues before considering librashader for a required CI gate. Visual
equivalence and driver-level invalid-shader detection remain unverified.
