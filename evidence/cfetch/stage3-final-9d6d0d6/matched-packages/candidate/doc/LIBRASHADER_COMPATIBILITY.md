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
not by itself identify where or why the signal is lost. A subsequent
floating-point probe and binding investigation are described below.

## Neo Geo MVS D3D12 binding investigation

The following observations apply to the pinned librashader CLI on the D3D12
configuration above, with the 320x224 MVS fixture, frame 1, and
`OriginalFPS=59.19`. They do not establish the behavior of every backend,
preset, or librashader version.

- A diagnostic pass appended after `legacy-sys-sync` sampled its actual
  `R16G16B16A16_SFLOAT` intermediate and displayed RGB with an opaque alpha.
  RGB was still zero everywhere; encoding the source alpha as
  `0.5 + 0.5 * alpha` also showed a constant zero source alpha. The black
  result was therefore not solely caused by PNG alpha or clamping.
- A diagnostic variant that retained the sync calculation reported timing
  mode 19, storage length 405504, packed width 1024, and a successful
  texture-fit check for the 2048x2048 source and output. This does not indicate
  a storage-capacity failure.
- In the fragment stage, a diagnostic variant read `OriginalSize.xy` as
  `(2, 0)`, `SourceSize.xy` as `(0, 2)`, and `OutputSize.xy` as `(0, 0)` when
  rendered as the final pass. These match the first three columns of librashader's
  default final-pass MVP matrix, rather than the expected size uniforms.
  Replacing both fragment `SourceSize` and `OutputSize` with 2048x2048 in a
  diagnostic copy restored visible RGB. Replacing either one alone did not.
- The HLSL produced for the unmodified sync fragment declares its push
  constant buffer without an explicit register. Compiling that HLSL with DXC
  assigned the push buffer to `b0`; librashader's D3D12 root signature
  instead binds the MVP UBO at `b0` and the push buffer at `b1`. In a
  diagnostic copy, making the fragment also reference the MVP caused DXC to
  assign the UBO to `b0` and the push buffer to `b1`; the floating-point
  probe then recovered visible RGB and varying sync alpha.

The HLSL register assignment can be inspected with DXC on `PATH`:

```powershell
$cli = ".\external\librashader\target\release\librashader-cli.exe"
& $cli transpile --shader ".\out\shaders\legacy-sys-sync.slang" --stage fragment --format hlsl --version 6_0 | Out-File -Encoding ascii ".\var\sync-fragment.hlsl"
dxc -T ps_6_0 -E main -Fo ".\var\sync-fragment.dxil" ".\var\sync-fragment.hlsl"
dxc -dumpbin ".\var\sync-fragment.dxil"
```

Together these observations strongly implicate a constant-buffer binding
collision in librashader's D3D12 HLSL path. The runtime first attempts direct
SPIR-V-to-DXIL and silently falls back to HLSL if pipeline creation fails; the
CLI does not report which path was used, so that selection has not been
independently confirmed. RetroArch's D3D12 Slang processing explicitly
assigns the UBO to binding 0 and the push constant buffer to binding 1 in
both stages before HLSL generation. This source comparison is not a
pixel-equivalence test.

The uniform substitution and MVP reference were diagnostic experiments, not
production fixes. The later uniform cyan and green intermediate PNGs are not
the storage-fit magenta marker and should not be interpreted without further
investigation. Results from a local upstream binding candidate are recorded
below; the center-spot checks do not establish visual equivalence.

### Upstream fix status

The HLSL candidate and Neo Geo D3D12 checks below were performed in a separate
checkout with the pinned input data; this repository's submodule and
production shaders remain unchanged. The fix has been submitted upstream in a
pull request. Wait for its outcome before implementing a local shader
workaround, and keep the submodule pin unchanged until an upstream change is
available and reviewed.

### Local upstream binding candidate

The candidate was implemented in the separate librashader checkout at
`9d0116f86aadb866b0275b19a9fe48ee29b165e7`; this repository's submodule and
production shaders were left unchanged. The HLSL compiler now maps UBOs to
`b0` and push constants to `b1` in both stages using SPIRV-Cross's HLSL
resource-binding API. Before compiling, it clears the generic `Binding=1`
decoration added by semantic reflection: HLSL push constants use a separate
`PushConstantBuffer` mapping, and the decoration prevented that mapping from
matching.

The regression compiles two maintained shader fixtures. Both use MVP only in
the vertex stage and read push constants in both stages; one has no fragment
UBO and the other actively reads one. The test asserts the generated HLSL
register declarations:

```powershell
cargo test -p librashader-reflect hlsl_buffer_bindings_are_normalized_per_stage -- --nocapture
```

Result: `1 passed`. A local native D3D12 CLI was built from the patched
checkout with HLSL forced and caches disabled. In the three-pass, 2048x2048
MVS diagnostic, mean Rec. 709 luma recovered from zero to `0.0263409343`.
Captured runtime HLSL declared `UBO : register(b0, space0)` and
`Push : register(b1, space0)` in both stages.

The full three-mode Neo Geo matrix then passed the harness's 1% center-spot
check at a 1920x1080 viewport:

```powershell
python tests/harness/compile-retroarch.py --backend librashader --librashader-cli C:\Users\Westley\source\repos\librashader\target\release\librashader-cli.exe --system neogeo --preset arcade/neogeo.slangp --driver d3d12 --timings
```

Result: `PASS=3`; MVS `17.9145%`, AES `28.9519%`, and AES PAL `28.3415%`
center-spot luminance. These are smoke/brightness checks, not pixel
equivalence or visual inspection. With CLI defaults restored, the same matrix
also returned `PASS=3`. Automatic pipeline selection is not reported by the
CLI, so the direct-DXIL-versus-HLSL path and compiled DXIL resource bindings
were not independently verified. The candidate has not been merged upstream;
keep the submodule pin unchanged until an upstream change is available and
reviewed.

### Deferred follow-up: shader workaround

Do not start this work until the upstream pull request's outcome is known. If
an upstream fix is unavailable:

1. Work on copied diagnostic shaders and prefix presets first. Keep the
   preceding passes and the sync stage's floating-point framebuffer; append
   an opaque RGB/encoded-alpha probe instead of interpreting its PNG alpha
   as picture transparency.
2. Test whether an explicit binding on the shader's push-constant declaration
   survives preprocessing, reflection, and HLSL translation and produces `b1`
   in both compiled stages. Treat this as a candidate, not an established
   workaround; verify RetroArch Vulkan and D3D12 compatibility as well.
3. If explicit binding is insufficient, investigate carrying the needed size
   values through flat vertex outputs so the fragment does not read the
   misbound push buffer. Audit all fragment push-constant reads, including
   sync type, and check varying limits and stage interfaces. This approach
   can require more than changing `SourceSize` and `OutputSize`.
4. Retain the MVP-reference experiment only as diagnostic evidence. A tiny
   added MVP contribution changes signal values and relies on keeping an
   otherwise unused buffer alive; a zero contribution may be optimized away.
   Do not ship either trick or hard-coded texture dimensions as a fix.

For either track, verify the expected size uniforms, valid storage geometry,
visible sync-stage RGB, and varying sync alpha before testing later passes.
Then run the full MVS, AES, and AES PAL matrix with the existing 1% center-spot
check and inspect the picture and intermediates. A recovered early stage is
not full-preset acceptance; investigate the cyan/green outputs if they persist.
Record exact commands, results, compiler path, and remaining limitations here.
Prefer the upstream fix; consider a shader workaround only if it preserves
signal semantics and passes the affected RetroArch and librashader checks.

## Native Vulkan allocation and output size investigation

The original evaluation above used revision `9d0116f86aadb866b0275b19a9fe48ee29b165e7`.
The following investigation used the current pinned revision
`e4940fe7793f22ab22e7815e010a1ecd509b78d9` on the same NVIDIA system.
The pinned CLI still fails on `consumer/sfc_snes.slangp` with
`Invalid AllocationCreateDesc`.

The Vulkan runtime unconditionally allocates a UBO for every pass. For a pass
without a reflected UBO, `init_passes` sets its size to zero. An instrumented
isolated build reported pass 0 requesting a zero-byte buffer, with Vulkan
memory requirements of size 0 and alignment 64; gpu-allocator 0.28.0 rejects
zero-sized requirements. The failure is not evidence that GPU memory is
exhausted. In a separate experiment, allocating 16 bytes instead for the zero
case let the full SFC and MD RGB presets render. This is diagnostic evidence,
not a proposed production fix: a real fix should handle absent UBOs correctly
and test both UBO-free and UBO-using passes.

The allocation-only experiment also exposed a separate CLI bug: requesting
1920x1080 with an 800x600 input returned an 800x600 PNG. The render target uses
the requested dimensions, but the viewport, transfer image, blit extents, and
PNG readback use the input dimensions. The normal harness previously checked
output dimensions only for intermediate renders; it now checks final renders
as well.

An isolated experimental CLI propagated the requested size through those
output paths and used the 16-byte allocation experiment above. With a
no-UBO passthrough shader and an 800x600 input, Vulkan produced 800x600,
1920x1080, and 320x240 PNGs. Each was pixel-identical to an ImageMagick
nearest-neighbor reference at its respective size (`magick compare -metric AE`:
0). The candidate also passed the full Neo Geo MVS, AES, and AES PAL
center-spot matrix at 1920x1080 (`PASS=3`); this is not visual equivalence.
The tests did not use Vulkan validation layers or cover other devices.

The candidate matrix was run with the experimental CLI selected explicitly:

```powershell
python tests/harness/compile-retroarch.py --backend librashader --librashader-cli $experimentalCli --system neogeo --preset arcade/neogeo.slangp --driver vulkan --timings
```

Neither experiment modifies the pinned submodule or constitutes an upstream
fix. Proper fixes and regression coverage remain necessary before relying on
the pinned native Vulkan path.

An uncommitted candidate on the separate librashader `fix-vulkan` branch
(based on `9d0116f86aadb866b0275b19a9fe48ee29b165e7`) replaces the dummy
allocation with absent UBO storage, and propagates the output size through the
Vulkan CLI readback path. Its opt-in GPU regression test passed for UBO-free,
push-constant-only, UBO-backed, and mixed passes at input, smaller, and larger
output sizes. The full Neo Geo Vulkan matrix also passed `PASS=3` using that
candidate. The GPU regression also passed with `VK_LAYER_KHRONOS_validation`
enabled; the loader confirmed the layer was inserted, with no validation
errors reported. The pinned submodule is unchanged; upstream review and
testing on other devices remain outstanding.

## Open visual and Vulkan issues

- The reported black Neo Geo viewport passes the center-spot check with both
  the local forced-HLSL binding candidate and the CLI's default automatic
  D3D12 pipeline. Visual equivalence remains unverified; the fix is awaiting
  upstream review.
- The pinned Vulkan runtime's no-UBO allocation and the CLI's resized-output
  handling remain unfixed upstream.

The harness requests a 1920x1080 viewport for librashader renders. The fixed
Neo Geo D3D12 matrix passed at that size; the Vulkan results above require an
isolated experimental build.

**Decision: keep the optional check out of the default/required test gate.**
The local forced-HLSL D3D12 candidate passes the Neo Geo brightness matrix,
but it is not an upstream release and native Vulkan allocation failure remains
unresolved. Resolve the remaining backend issue before considering librashader
for a required CI gate. Visual equivalence and driver-level invalid-shader
detection remain unverified.
