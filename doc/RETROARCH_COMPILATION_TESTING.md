# RetroArch preset compilation

This optional smoke test launches built presets in stable and nightly RetroArch
with Vulkan and, on Windows, D3D12. It is separate from Python unit tests and
does not establish rendering correctness.

## Setup

1. Install the [build dependencies](../CONTRIBUTING.md#2-local-environment)
   and run `python build.py`.
2. Copy [retroarch.example.json](../.vscode/retroarch.example.json) to
   `.vscode/retroarch.local.json`. Supply paths to both RetroArch releases, a
   Vulkan cfg, and on Windows a D3D12 cfg. Add each locally available system's
   core and content; both releases use the same core and content paths.
3. Use dedicated test cfg files and content. Config saves are disabled, but
   RetroArch and cores may still write saves or other data.

The shared [retroarch.json](../.vscode/retroarch.json) specifies `preset_dir`,
`timeout_seconds`, and system `presets` patterns. Patterns are case-sensitive
and match paths relative to `preset_dir`; `*` also matches directory
separators. A system-specific preset with no mapping or no configured local
system produces a warning and is skipped. Matching multiple systems is an
error. Generic `aaa-generic-*.slangp` presets run on every locally configured
system, including those without portable mappings.

Relative paths are resolved from their respective JSON file. When upgrading an
old configuration, move `preset_dir`, `timeout_seconds`, and system `presets`
patterns into the portable file; the local file accepts only executable, cfg,
core, and content paths. `--config PATH` and `--portable-config PATH` select
alternate local and portable files.

## Selecting cases

Start with the cases relevant to the change, for example:

```bash
python tests/harness/compile-retroarch.py --system sfc --release stable --driver vulkan
python tests/harness/compile-retroarch.py --system sfc --release stable --driver vulkan --preset consumer/sfc_snes.slangp
```

Selectors can be repeated. `--preset` requires the exact path relative to
`preset_dir`, using `/` separators, including on Windows. To test an unmapped
preset, provide both `--preset` and `--system`. Both releases, the platform's
required cfg files, and every configured system are validated even for a
subset.

Add `--dry-run` to validate configuration and selection and list cases without
launching RetroArch, compiling shaders, or creating logs:

```bash
python tests/harness/compile-retroarch.py --system sfc --release stable --driver vulkan --dry-run
```

For a complete matrix when warranted, run
`python tests/harness/compile-retroarch.py` or the **Compile Scanline Classic
presets** VS Code task. Resolve mapping warnings for complete coverage; warnings
alone do not cause failure.

`--backend retroarch` is the default; `--backend librashader` or `--backend
both` selects the optional librashader compiler. Librashader runs each selected
preset and driver for every supported timing-profile size/mode pair, without
duplicating cases for `--release`. Librashader-only runs use portable mappings,
not local RetroArch configuration; supply `--system` if the portable config has
no mappings. See [librashader testing](LIBRASHADER_COMPATIBILITY_TESTING.md).

## Results and limitations

Runs show compact progress indicators by default (`.` pass, `x` expected
failure, `F` failure, `T` timeout, `E` error), followed by a summary and
failure diagnostics. Add `--verbose` to show every case and its paths.
RetroArch's inherited process output is saved in a `.process.log` sidecar.
Dry runs always list the selected cases.

Each RetroArch case starts a separate process with an empty temporary shader
cache and stops at the debug audio-driver-start marker. The harness stops only
the process it started. English log messages and an enabled audio driver that
emits the marker are required. It checks the final log for `[ERROR] [Slang]`,
`[ERROR] [Vulkan]`, `[ERROR] D3DCompile`, and `[ERROR] [GLCore]`.

Nightly's exact two-channel format lookup errors tracked in
[RetroArch #20365](https://github.com/libretro/RetroArch/issues/20365) are
`XFAIL`; the harness continues to the stopping point to detect other errors.
Other video errors still fail, including possible consequences of the format
error. Stable has no exception; a case without that diagnostic is `PASS`, not
`XPASS`. An expected failure is not a successful compile and may prevent
later passes from being tested.

Other errors and warnings do not fail the test. Audio startup does not confirm
that the requested preset or driver loaded. Errors after the stop and visual
errors are not detected. Logs persist in `var/retroarch-test-logs/`. Exit
codes are 0 for passes and expected failures, 1 for other matching video
errors, 2 for timeouts, and 3 for configuration or process errors; the
highest applicable code wins.

`--timings` writes a `.timings.json` sidecar per case with observed shader
start, RSLC completion, direct-HLSL, display-server, and audio-start markers,
outcome, and any natural process exit code. Times start just after launch;
polling and buffering limit precision, and markers found only in the final
read are assigned the stopping time. Intervals include all intervening work,
not just compilation. The last interval is censored at the stopping time;
`null` exit code means the harness stopped a still-running process.
Librashader sidecars instead record total CLI elapsed time.
