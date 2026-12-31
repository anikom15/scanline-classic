# Contributing

Thank you for contributing to Scanline Classic. Keep changes focused,
preserve deterministic generation and PresetGen compatibility, and report
the validation performed and its results.

## 1) Repository model and source of truth

Edit `presetdata/`, `shaders/`, scripts, and other source inputs, not generated
`out/` or `out-trim/`. Build-generated timing and filter includes belong in
`out/shaders/include/`; their source-tree counterparts are IDE prototypes.
Update prototypes when their generators' interfaces change.

Preset inputs compose reusable pipelines and parameter sets. Follow existing
category and naming patterns, keep pipeline wiring modular, and use the
vendored PresetGen schemas. Beam inputs require complete mip chains
(`mipmap_input: true`) while the RSLC `textureQueryLevels` HLSL workaround is
in use. For shader structure and style, follow the
[shader authoring checklist](doc/SHADER_AUTHORING_CHECKLIST.md). Timing
contracts and generated filter data are documented in
[timing profiles](doc/TIMING_PROFILES_PLAN.md) and
[filter taps](doc/filter_taps.md), respectively.

Passes read shared timing and setup data from send textures through the
[contract fetch API](doc/cfetch/CONTRACT_FETCH_API.md). A preset must list the
send pipelines its graph needs before the pipeline that contains `FrameH`; see
[send pipeline placement](doc/cfetch/CONTRACT_FETCH_MIGRATION_PLAN.md#send-pipeline-placement-contract).

## 2) Local environment

Python 3.12 is CI's version. Initialize submodules and install dependencies:

```bash
git submodule update --init --recursive
python -m pip install -r requirements.txt
```

`build.py` uses the repository's `.venv` interpreter when available.
Commands below run from the repository root.
Python functions and methods in root scripts, `scripts/`, and `tools/` require
nonempty docstrings, including nested and asynchronous functions; `main` is
exempt.

### Windows PowerShell

The [workspace](scanline-classic.code-workspace) configures integrated
terminals, but a separate or profile-free PowerShell may not inherit those
settings. For tools installed at the workspace's paths, set the current
process's path as follows; adjust paths to match the machine:

```powershell
$env:PATH = "$env:USERPROFILE\.cargo\bin;C:\msys64\clang64\bin;C:\msys64\mingw64\bin;$env:PATH"
```

Use the existing virtual environment directly, without activation:

```powershell
& .\.venv\Scripts\python.exe --version
& .\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_NAME.py" -v
```

Replace `python` in the commands below with `& .\.venv\Scripts\python.exe`
in PowerShell. If `.venv` does not exist, create it with
`python -m venv .venv`, then install the dependencies above using its Python.
Environment changes apply only to the current process; include setup and the
selected command in the same shell invocation when shells are short-lived.
Rust/librashader work also needs the workspace's Rust and compiler environment;
see [librashader setup](doc/LIBRASHADER_COMPATIBILITY_TESTING.md#environment-setup).

## 3) Build and validation

Select validation based on the change:

- Local changes: focused tests and relevant lint.
- Shared contracts or includes, generators, or pipeline wiring: also run
  affected integration tests and build validation.
- GPU-dependent numerical behavior: relevant GPU tests where available.
- Release or explicit review gates: the required broader validation.

Broaden further when failures warrant it. Documentation-only changes do not
need a shader build or GPU tests. Do not equate CPU tests or compilation with
GPU rendering validation.

| Change or purpose | Command |
| --- | --- |
| Focused Python tests | `python -m unittest discover -s tests -p "test_NAME.py" -v` (replace the pattern) |
| Python syntax and docstring lint | `python scripts/lint_py.py` |
| Shader lint | `python scripts/lint_shaders.py` |
| Shader structural checks | `python scripts/lint_shaders.py --strict-structure` |
| Distribution build | `python build.py` |
| Build with strict shader lint | `python build.py --lint-shaders --strict-structure` |
| Trim packaging, after a build | `python build-trim.py` |

For shader or pipeline changes, use relevant focused tests and lint; run strict
structure and the build gate before review when applicable. For trim changes,
check `trim-rules.txt` and validate the trimmed build. Optional local
pre-commit shader lint: `git config core.hooksPath .githooks`.

### Tests

Write focused regressions for changed behavior and meaningful edge cases;
prefer independent expected values, not source-text assertions. Timing
expectations come from `presetdata/timing-profiles.json`. Evaluation-only tests
and support live in `tests/experiments/`; production behavior tests stay in the
main test tree and shared harnesses in `tests/harness/`.

Full discovery, when warranted, is
`python -m unittest discover -s tests -p "test_*.py" -v`.

Vulkan consumer precision and timing texture tests are grouped under
`tests/shader_tests/`. Select them with discovery patterns
`test_consumer_*.py` and `test_timing_texture_*.py`, respectively.

For local process-isolated execution, `python scripts/run_unittests.py` defaults
to three workers for CPU-only tests and six when `SCANLINE_VULKAN_TESTS=1` opts
into the profiled GPU suite. Use `-j 1` for serial execution or `-j N` to
override the worker bound. Use `-p "test_NAME.py"`
for discovery by filename, or supply unittest module, class, or method
selectors.
The runner reports compact unit progress and failure details; add `-v` for
individual results and all captured output. Native and child-process output
from failing tests is included without `-v`. The runner terminates its owned
worker process tree on completion, worker failure, or interruption. Modules
with module fixtures stay together; other work is grouped by class. Parallel
settings are workload- and machine-dependent; the reference profile is recorded
in [test parallelization](doc/test/TEST_PARALLELIZATION_PROFILE.md).
Existing serial unittest commands remain supported.
The split-test ID mapping is described in
[test parallelization](doc/test/TEST_PARALLELIZATION_ID_MAPPING.md).

### Vulkan shader execution tests

GPU execution is opt-in via `SCANLINE_VULKAN_TESTS=1`. For prerequisites,
PowerShell setup, device selection, and a focused example, see
[Vulkan shader testing](doc/VULKAN_SHADER_TESTING.md). For optional librashader
checks, see
[librashader testing](doc/LIBRASHADER_COMPATIBILITY_TESTING.md).
Librashader defaults to five cases at a time on supported platforms;
`--librashader-workers 1` selects serial execution. RetroArch uses parallel
release lanes by default for all configured content; use `--serial-releases`
to force serial execution. See the backend guides and
[the reference profile](doc/test/TEST_PARALLELIZATION_PROFILE.md) for limits.

### RetroArch preset compilation

After setup, select a relevant preset and configuration, for example:

```bash
python tests/harness/compile-retroarch.py --system sfc --release stable --driver vulkan --preset consumer/sfc_snes.slangp
```

Setup, selectors, safety, and limitations are in
[RetroArch compilation testing](doc/RETROARCH_COMPILATION_TESTING.md).
Compilation checks use the same compact progress indicators; add `--verbose`
for case identities, successful output paths, and timing sidecars.
Stable and nightly run in parallel by default, with each release kept serial;
`--serial-releases` forces serial execution. See the testing guide for
ownership and isolation limits.

### Single-shader compilation

For isolated shader compilation and harness catalog maintenance, see
[single-shader testing](doc/SINGLE_SHADER_TESTING.md). Structural stubs are
not functional signal chains; preset compilation remains the integration test.

## CI

CI runs Python lint, full unittest discovery, and the build with shader and
Python lint; strict structure is enabled for pushes and pull requests targeting
`master`. A push to `master` also builds the trimmed distribution. CI's
broader checks do not imply that every local change needs the full suite.

### Dev prereleases

Push a version tag matching `v*` on a commit already reachable from remote
`dev`, after this workflow has been committed to that commit:

```bash
git switch dev
git pull --ff-only origin dev
git tag v11.0a3
git push origin v11.0a3
```

The tag push runs the Python lint, full unittest discovery, and the normal
shader/Python lint build gate, then builds the trimmed distribution. If all
checks pass, GitHub publishes a prerelease with generated notes and
`scanline-classic-out.zip` and `scanline-classic-out-trim.zip`. Both ZIPs
contain the distribution contents at their root. A tag whose commit is not
reachable from `origin/dev` fails without publishing.

The workflow must exist in the tagged commit; tagging an older commit without
it will not start this workflow. A rerun cannot replace an existing release:
resolve any existing release or tag deliberately before retrying. Repository
Actions settings must allow the workflow to write repository contents.

## Submitting changes

Keep each change coherent, update affected documentation, and include exact
validation commands and outcomes in the pull request. Do not commit generated
output. Explicitly note relevant tests not run or unavailable.
