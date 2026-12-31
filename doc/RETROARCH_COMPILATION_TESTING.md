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
   Stable and nightly must be in separate installation directories and their
   configured system directories must not overlap. Config includes are not
   supported by the isolation check.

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

Stable and nightly run in parallel by default for all configured content.
Each case copies its configured content file into a private temporary directory,
including the track files referenced by a CUE sheet,
so both release lanes can read it independently. Each release remains serial
across drivers and presets. `--serial-releases` forces the serial fallback;
`--parallel-releases` remains available to explicitly request parallel mode.
On the reference machine, the measured
two-case SFC Vulkan workload was 14% faster in parallel in a single sample.
That result does not establish performance for other content types; see
[the profile](test/TEST_PARALLELIZATION_PROFILE.md).
Cross-process locks also enforce one case per release across harness
invocations. Lock acquisition waits up to 120 seconds, then reports an error.
Locks are advisory and do not control RetroArch processes started separately.
An independent, authenticated loopback guardian retains leases during
cleanup. On Windows, it preserves abandoned ownership records after a scheduler
or supervisor crash because job accounting alone cannot confirm that every
child has exited. Guardian crashes also leave records that prevent conflicting
cases from starting while cleanup may still be in progress.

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
Save, state, cache, screenshot, playlist, recording and remapping directories
are temporary per case. Core options and configuration/remapping inputs are
copied when present; history paths are private and runtime logging is disabled.
Configured content files are copied into each case's temporary directory, so
concurrent release lanes do not share a writable content path. The harness does
not coordinate with external processes that modify the source content.
Installation and system directories are also locked across harness invocations. Lock files
remain under the Windows Public folder or `/tmp` on POSIX; they do not
represent live ownership when no process holds a lock. Unlike the lock files,
ownership records under the `leases` subdirectory can remain after a guardian
crash, or after an abandoned Windows lease. A conflicting run reports the
specific record and fails closed. Use OS process tools to check that the owned
RetroArch processes for the release and paths recorded in that file have exited,
then remove only that record before retrying. Do not terminate unrelated
processes; if ownership or exit cannot be verified, leave the record in place.
Never remove an active record. Other, nonconflicting cases can still run. These
protections require cooperating harness versions; they do not control
separately started RetroArch processes.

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

Use `--repeat N` (N greater than 1) for a focused RetroArch timing run.
Select one release, driver and system and provide each preset with
`--preset`. The harness enables timing sidecars and runs serial rounds,
following the given preset order in the first round and reversing the order
in alternating rounds. Each launch starts with an empty RetroArch
application cache. Driver and OS caches follow the host configuration.

The run directory contains `repeat-summary.json` with the selected inputs,
raw samples, and the count, median and min/max per preset. It reports
startup elapsed time separately from the interval between the first shader
start and audio start. The latter estimates the compile window and includes
other startup work during that interval. Missing or indistinguishable
markers leave that sample out of the compile-window statistics. Failed
cases stay in the report and are excluded from both statistics. A repeated
run returns a nonzero exit code for XFAILs as well as other failures.
