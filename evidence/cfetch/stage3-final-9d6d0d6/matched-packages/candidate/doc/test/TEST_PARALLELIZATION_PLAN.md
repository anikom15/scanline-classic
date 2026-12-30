# Local test parallelization plan

## Objective and scope

Reduce local validation wall time without changing test coverage, numerical
acceptance criteria, compilation verdicts, or process ownership.
Use the RTX 4060 Ti 16 GB as the reference GPU, not as a universal concurrency
recommendation.

Only implement:

- Logical decomposition of large test modules/classes.
- Bounded, process-isolated unittest scheduling.
- At most one stable and one nightly RetroArch instance concurrently.
- Independently controlled librashader concurrency.
- Reference-machine profiling and contributor instructions.
- Shared-file fixes and focused regressions directly required by concurrency.

Defer CI changes. Do not modify production shaders, numerical thresholds,
PresetGen's pinned dependency, or build algorithms. Do not introduce a general
workflow scheduler, automatic hardware tuning, or a persistent GPU service.
Do not increase timeouts merely to make an overloaded configuration pass.
Use Vulkan only for intermediate RetroArch and librashader validation and
profiling. Defer comprehensive D3D12 validation to the final gate, after the
parallel schedulers are implemented. This changes neither backend coverage nor
the release-lane limits.

## Existing boundaries

- Tests currently use `unittest` discovery. Retain that framework and the
  existing serial commands; see [contributor instructions](../../CONTRIBUTING.md).
- [Vulkan execution](../../tests/harness/vulkan_compute.py) launches native
  subprocesses and uses content-addressed caches with atomic publication.
  Review all directly used cache writers before treating parallel use as safe.
- [Compilation testing](../../tests/harness/compile-retroarch.py) currently loops
  serially over RetroArch and librashader cases, with separate run directories.
- [The full build](../../build.py) already runs PresetGen concurrently.
  Independent output trees may be built in parallel, but do not generate into
  the same output or rebuild a tree while tests read it.
- [Trim packaging](../../build-trim.py) depends on a completed full build.
  Different output names alone do not remove that dependency.

## Milestones

Complete each correctness gate before using its results to select concurrency.
Milestones 3 and 4 can be implemented independently after milestone 1.

### Progress

- Milestone 1: baseline and workload inventory committed in `734b2d1`.
- Milestone 2: the test split, ID mapping, and bounded unittest runner were
  committed in `c2bb0de`. The mapping regression checks the recorded inventory;
  performance recommendations and final confirmation are recorded in the
  [Milestone 5 profile](TEST_PARALLELIZATION_PROFILE.md).
- Milestone 3: release lanes, cross-process ownership, runtime isolation, and
  their focused correctness checks are implemented, including forced
  supervisor and guardian termination. Windows abandoned leases now require
  manual recovery as described below. The selected stable and
  nightly Vulkan reference cases pass in serial and parallel modes. Concurrent
  release lanes now use per-case copies of all configured content files. The
  final D3D12 matrix passed in Milestone 5.
- Milestone 4: complete. Bounded librashader case scheduling and private
  per-worker caches passed the focused correctness checks. The Windows cleanup
  limitation and required recovery are documented below and in the backend
  instructions.
- Milestone 5: complete. Final defaults are three CPU-only unittest workers,
  six Vulkan unittest workers, five librashader workers where private caches are
  supported, and parallel RetroArch release lanes for all configured content.
  Serial fallbacks remain available. The selected librashader D3D12 matrix
  passed all 32 cases at its five-worker default, below the effective 8 GiB
  VRAM ceiling. Reference profiles, crash-reaping and lease-index fixes,
  validation evidence, and the accepted confirmation limits are recorded in the
  [profile report](TEST_PARALLELIZATION_PROFILE.md).

Milestone 3 validation on the reference worktree:

```powershell
& .\var\milestone3-venv\Scripts\python.exe build.py --jobs 1
& .\var\milestone3-venv\Scripts\python.exe scripts\run_unittests.py -j 2 test_retroarch_harness test_parallel_unittest_runner
& .\var\milestone3-venv\Scripts\python.exe scripts\lint_py.py
& .\var\milestone3-venv\Scripts\python.exe tests\harness\compile-retroarch.py --system sfc --driver vulkan --preset consumer/sfc_snes.slangp --timings --verbose
& .\var\milestone3-venv\Scripts\python.exe tests\harness\compile-retroarch.py --system sfc --driver vulkan --preset consumer/sfc_snes.slangp --timings --verbose --parallel-releases
$env:PATH = "C:\msys64\usr\bin;$env:PATH"
& C:\msys64\usr\bin\python3.exe -m unittest discover -s tests -p "test_retroarch_harness.py" -k broker -k scheduler_crash -k supervisor_crash -k guardian_crash -k ownership_records -k interruption -k two_harness -v
```

The build and lint passed. The combined runner reported 83 tests and one
intentional GPU skip, with no failures; nine focused MSYS POSIX tests passed.
The tests cover overlapping release lanes, two harness processes, nested shared
paths, errors, timeouts, and interruption, scheduler-crash, and
supervisor-crash cleanup. An independent guardian owns the leases during
cleanup. Persistent records fail closed if the guardian dies and, on Windows,
if a lease is abandoned; they require manual recovery after verifying that
owned processes have exited. Both compilation commands returned `PASS` for both
selected cases, matching the Milestone 1 verdicts. Warnings for unconfigured
non-SFC systems were expected.
These checks are not a performance comparison;
unrelated GPU activity was not independently monitored.

Milestone 4 validation on the reference worktree:

```powershell
& .\var\milestone3-venv\Scripts\python.exe scripts\run_unittests.py -j 2 test_retroarch_harness test_parallel_unittest_runner
& .\var\milestone3-venv\Scripts\python.exe scripts\lint_py.py
$env:PATH = "C:\msys64\usr\bin;$env:PATH"
& C:\msys64\usr\bin\python3.exe -m unittest discover -s tests -p "test_retroarch_harness.py" -k librashader -k intermediate -k comparison -k broker -k supervisor_crash -v
$env:PATH = "C:\msys64\clang64\bin;C:\msys64\mingw64\bin;$env:PATH"
& .\var\milestone3-venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --system pce --driver vulkan --preset consumer/pceav-send.slangp --compare-preset consumer/pceav.slangp --timings --verbose --librashader-workers 1
& .\var\milestone3-venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --system pce --driver vulkan --preset consumer/pceav-send.slangp --compare-preset consumer/pceav.slangp --timings --verbose --librashader-workers 2
```

The Windows runner ran 92 tests with two skips and no failures, Python lint
passed, and the focused MSYS run ran 32 tests with two skips and no failures.
The MSYS scheduling tests simulate a supported POSIX platform; actual
MSYS/Cygwin parallel execution is
rejected because the native Windows CLI cache cannot be verified there.
The one- and two-worker Vulkan runs each produced 18 PASS results across the
same six PCE candidate/reference pairs; all comparison values were 0.0.
A separate Vulkan render confirmed the pinned CLI populated its private
worker cache. D3D12 validation and performance profiling remain in Milestone 5.

The Windows runner initially failed the existing
`test_supervisor_crash_keeps_lane_until_owned_child_exits` assertion before
passing on rerun. Ten subsequent isolated runs produced two failures of the
same assertion. Diagnostic runs confirmed that the still-unsignaled process
had the original child's creation time, excluding PID reuse. Windows job
accounting can report zero active processes before terminated process handles
are signaled; `WindowsJob.terminate` currently relies on that count. See
[TerminateProcess](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-terminateprocess).
Do not treat a job cleanup's return as proof that all owned Windows children
have exited until this is fixed. As a fail-closed mitigation, the Windows
guardian retains abandoned ownership records after cleanup; conflicting runs
cannot proceed until the user verifies process exit and removes the record. A
complete fix must account for processes created during cleanup, not just wait
on a potentially incomplete PID snapshot. The revised fail-closed crash
regression passed 15 isolated repetitions. The serial and parallel RetroArch
Vulkan reference commands above each passed both selected cases after the
mitigation.

### 1. Establish coverage and timing baselines

1. Record the source revision, Python version, CPU, RAM, GPU, driver, OS,
   selected Vulkan device, compiler versions, and compilation backend versions.
2. Capture discovered unittest IDs, skips, outcomes, and per-unit elapsed time.
   Capture compilation case identities and outcomes, including expected failures.
3. Select fixed workloads covering CPU tests, GPU compute, GPU fragment
   readback, stable/nightly RetroArch Vulkan, and librashader Vulkan.
   Include both expensive and short cases; retain the exact selectors.
4. Run unittest workloads serially three times for each applicable cold/warm
   cache condition. Run each RetroArch or librashader workload once; retain its
   case identities and verdicts, including expected failures. Record existing
   failures rather than accepting them as new behavior.
5. Record the cache condition precisely. Use only dedicated, explicitly scoped
   benchmark cache locations for cold runs; never clear another run's cache.
   Keep RetroArch's per-case empty shader cache unchanged.

**Exit:** A reproducible workload manifest, coverage inventory, serial result
baseline, three timing samples per unittest workload/cache condition, and one
sample per RetroArch or librashader workload. Missing prerequisites or unstable
baseline cases are explicitly identified; those cases cannot support a speedup
claim. D3D12 is deferred to the final gate.

The reference inventory, workload selectors, measurements, and limitations are
recorded in [the Milestone 1 baseline](TEST_PARALLELIZATION_BASELINE.md).

#### Reference worktree handoff

The recorded baseline was collected on Windows from source revision
`eb86c7b4737b5f495f87fcc7cff920ab46ee9931` with uncommitted Milestone 1
changes. The detailed CPU, GPU, OS, driver, compiler, and backend versions are
in the [baseline](TEST_PARALLELIZATION_BASELINE.md). Paths below are relative
to the repository root. Resources under `var\`, `out\`, the local VS Code
configuration, and the built CLI are ignored worktree resources; recreate them
when absent.

- Use `var\test-baseline-venv\Scripts\python.exe` (CPython 3.14.2) for the
  recorder, tests, and build. The MSYS Python 3.14.11 interpreter is a different
  ABI; use CPython wheels for NumPy, SciPy, and Matplotlib. See the
  [Python setup](../../CONTRIBUTING.md) to install the repository requirements
  into this dedicated environment.
- The [baseline recorder](../../scripts/test_parallelization_baseline.py)
  reads [the workload manifest](TEST_PARALLELIZATION_WORKLOADS.json).
  Its exact PowerShell commands and cache conditions are in the baseline.
  Use the recorded serial runs as the reference controls. Unrelated GPU activity
  was not independently monitored, so report that limitation with comparisons;
  run future measurements serially with no unrelated GPU activity.
- Set `VULKAN_SDK` to the installed SDK and put its tools and the MSYS2
  compiler on `PATH`; this reference machine used Vulkan SDK 1.4.370.0,
  `glslangValidator`, `spirv-val`, and GCC 16.2.0. GPU tests require
  `SCANLINE_VULKAN_TESTS=1`; the recorder sets it for its GPU workloads.
  The selected Vulkan device was the sole eligible GPU, index 0. Override with
  `SCANLINE_VULKAN_DEVICE` only when device selection is needed. See the
  [Vulkan setup](../VULKAN_SHADER_TESTING.md).
- `var\emu\RetroArch.stable\retroarch.exe` and
  `var\emu\RetroArch.nightly\retroarch.exe` are the supplied releases.
  `.vscode\retroarch.local.json` maps them, the Vulkan configuration, SFC core,
  and SFC 240p content under `var\emu\RetroArch\`; it is local and ignored.
  Logs are written to `var\retroarch-test-logs\`. Never terminate processes
  that the current invocation did not start. See the
  [RetroArch setup](../RETROARCH_COMPILATION_TESTING.md).
- `external\librashader\target\release\librashader-cli.exe` is the CLI built
  from the pinned submodule; `magick` is required for image checks and
  `C:\msys64\clang64\bin` and `C:\msys64\mingw64\bin` must be on the child
  process `PATH`. Follow the [librashader build instructions](../LIBRASHADER_COMPATIBILITY_TESTING.md)
  if it needs rebuilding. Outputs are under `var\librashader-test-runs\`.
- `out\presets\consumer\sfc_snes.slangp` and its packaged shaders are generated
  by `build.py`; the baseline build used `--jobs 1`. Prepend the dedicated
  venv's `Scripts` directory to `PATH` when building. `build.py` prefers
  `.venv\Scripts\python.exe` if present, so ensure that interpreter is suitable
  or absent. Do not edit generated output or rebuild the tree while tests use it.
- The recorder creates uniquely scoped temporary caches under
  `var\test-baselines\`; warm samples are prewarmed and cold samples each start
  with an empty harness cache. OS, driver, and librashader caches were not
  controlled. RetroArch's per-case shader cache remains empty.

### 2. Split large tests and add bounded unittest scheduling

1. Split [consumer precision tests](../../tests/shader_tests/consumer_precision/)
   by actual dependencies and subject: storage/raster, Famicom phase/gates,
   field rates, presentation/beam, deskew/clamp, and display/bandlimit sampling.
   Split [timing texture tests](../../tests/shader_tests/timing_texture/) where
   transport, setup contracts, and phase/raster consumers form distinct groups.
   Refine these boundaries from the code; do not split by line count.
2. Keep related cases together. Move shared support to existing harnesses or a
   small directly needed helper. Avoid importing discoverable test classes into
   other test modules or duplicating expensive fixture initialization needlessly.
3. Record an old-to-new test-ID mapping. Preserve assertions, subtests, skips,
   independent oracles, and class/module fixture semantics.
4. Add the smallest local runner supporting existing discovery/selectors and
   bounded worker processes. Schedule logical classes/modules as work units;
   do not thread unittest methods that patch process-global state.
5. Provide an explicit worker override and a one-worker mode. Preserve complete
   failure/skip/subtest reporting and a nonzero status for test or worker errors.
   Do not silently retry a worker failure into success.
6. Audit shared cache paths and publication on Windows. Fix only demonstrated
   concurrency hazards. Preserve validation of generated content; do not replace
   atomic publication with direct writes to shared final paths.

**Exit:** Serial execution before/after has exactly the same mapped test
inventory and outcomes, with no duplicate or missing cases. Focused runner
tests demonstrate bounded concurrency, fixture execution, failure/subtest/skip
reporting, worker-error propagation, and cleanup. The selected CPU and GPU
workloads complete correctly at one and two workers.

### 3. Enforce RetroArch release lanes

1. Schedule cases into two serial lanes: stable and nightly. Each lane holds
   its slot from process launch through termination/reaping. Vulkan and D3D12
   cases of the same release share the same slot.
2. Allow stable and nightly to overlap; retain a fully serial option. These
   release limits are hard ceilings, not hardware-tunable worker counts.
3. Enforce release ownership across concurrent harness invocations using a
   small cross-process lock, with bounded waiting and explicit diagnostics.
   Do not locate the lock in an individual run directory or delete a live lock.
   Never terminate user-started RetroArch instances.
4. Isolate writable saves, states, and other core/runtime data needed by the
   selected workloads. Separate shader caches alone are insufficient.
   Treat configurations pointing both releases at one installation or shared
   mutable paths as requiring isolation or explicit rejection.
5. Keep case log/timing paths unique. Aggregate results in the parent and retain
   existing PASS/XFAIL/FAIL/TIMEOUT/ERROR classification and exit-code precedence.
   Begin case execution timing after launch, not while waiting for a lane.

**Exit:** Focused scheduling tests show maximum active counts of stable <= 1,
nightly <= 1, and total <= 2, including two harness invocations, timeout, and
error paths. Both lanes demonstrably overlap when enabled. Reference workloads
preserve case outcomes, and process cleanup releases ownership without affecting
unowned processes.

### 4. Add separate librashader scheduling

1. Add a positive worker-count override independent of RetroArch limits and
   unittest workers. Keep one-worker behavior available.
2. Schedule independent timing/preset/driver cases with bounded workers around
   the existing CLI subprocess calls; do not impose RetroArch release lanes.
3. Keep each candidate/reference comparison together as one scheduled unit.
   Keep an intermediate-render sequence together initially; parallelize across
   cases rather than adding nested stage or reference workers.
4. Preserve unique PNG, log, intermediate-preset, timing, and comparison paths.
   Read static input fixtures without modifying them.
5. Return structured case results to the parent for summary/error reporting.
   Preserve image checks, comparison thresholds, timeouts, and exit statuses.

**Exit:** Focused tests show the configured active-process bound, unique outputs,
correct comparison dependencies, and propagation of render/image/timeout
failures. One- and two-worker reference runs retain identical case identities
and verdicts; numerical comparisons meet the existing thresholds.

### 5. Profile and publish supported settings

1. Profile unittest/GPU, RetroArch, and librashader separately on the reference
   machine. Hold any internal build worker count fixed during comparisons.
   Do not run unrelated GPU workloads or GPU timing benchmarks simultaneously.
2. For unittest and librashader, start with 1, 2, and 4 workers; test higher
   counts only if throughput improves without correctness or resource issues.
   For RetroArch compare serial with the two release lanes.
3. Run three unittest trials per candidate/cache condition in varied order.
   Run each RetroArch or librashader candidate/cache condition once. Measure
   end-to-end wall time, per-case latency, verdicts, CPU/RAM, peak GPU memory,
   and timeout/error counts. Include discovery, launch, reporting, and cleanup
   overhead rather than reporting only dispatch timestamps. Record that
   parallel librashader worker caches start cold on every invocation, whereas
   serial mode uses its shared cache; do not describe those conditions as
   equivalent without independently controlling them.
4. For unittest, choose the lowest concurrency within 5% of the fastest valid
   median, and confirm it with five repeated runs and a serial control. For
   RetroArch and librashader, compare their single serial and candidate samples,
   choose the lowest concurrency within 5% of the fastest valid sample, and
   report the lack of repeated timing evidence. Verify the entire affected test
   inventory and selected Vulkan compilation matrix, not only the profiling subset.
5. Recommend concurrency only when unittest median, or the single RetroArch or
   librashader sample, improves by at least 10% over its serial control for the
   stated workload/cache condition. A single-sample comparison is preliminary,
   not a reliable general speedup claim. Otherwise retain serial guidance.
6. Document separate controls, exact commands, reference hardware/software,
   cold/warm results, and smaller-memory/slower-CPU guidance in the existing
   [contributor](../../CONTRIBUTING.md),
   [Vulkan](../VULKAN_SHADER_TESTING.md),
   [RetroArch](../RETROARCH_COMPILATION_TESTING.md), and
   [librashader](../LIBRASHADER_COMPATIBILITY_TESTING.md) instructions as applicable.
   Do not extrapolate one backend's optimum to another or promise gains on
   untested machines.

**Exit:** Five unittest confirmation runs and the single RetroArch and
librashader validation runs introduce zero new failures, skips, missing cases,
or timeouts and leave no owned processes running. On Windows, independently
verify that owned processes have exited rather than treating the job cleanup
return as proof; recover abandoned records and caches only as documented,
without affecting unrelated processes. Perform comprehensive D3D12
validation once at this final gate for both compilation backends; record case
identities and verdicts, and investigate failures rather than treating Vulkan
success as D3D12 evidence. Published settings
meet the speedup gate, or explicitly retain serial recommendations. Numerical
GPU checks pass on the actual GPU; compilation alone is not rendering evidence.
Run relevant Python lint and affected focused/integration tests, recording
exact commands and results. CI remains unchanged.

## Progress metrics

Maintain these in the implementation session or benchmark results, not as
manually updated counters in this plan:

| Metric | Required final state |
| --- | --- |
| Mapped test IDs / baseline IDs | 100%, with zero duplicates or omissions |
| Compilation cases / selected baseline cases | 100% |
| New failures, skips, and timeouts | 0 |
| Observed active workers / configured limit | Never exceeds limit |
| RetroArch active processes per release | Never exceeds 1 |
| Wall time and serial/parallel comparison | Unittest medians; one sample per compilation setting/cache condition |
| Reference confirmation runs | 5 for unittest; 1 for each compilation setting |
| Owned processes after completion/interruption | 0 |

## Traps to review before acceptance

These levels describe the impact if a trap occurs on a supported user path, not
the probability that the current implementation is failing. Addressed-strength
estimates summarize the controls and evidence recorded above: **Strong** means
the reachable risk has a direct mitigation and regression or run evidence;
**Moderate** means it is mitigated but evidence or scope is limited; **Partial**
means a documented reachable limitation remains.

- **Medium risk; Strongly addressed** — Windows process spawning, module
  imports, unittest fixtures, and mock isolation. The runner uses spawn on
  Windows, so import-time behavior and process-local mocks matter. Current
  fixture and reporting regressions exercise spawned workers; a regression would
  fail local validation or lose diagnostics.
- **Medium risk; Moderately addressed** — A logical split duplicating tests or
  leaving one dominant serial work unit. The old-to-new mapping regression
  checks for missing and duplicate IDs. Class/module work units can still leave
  an expensive unit serial, and the profile does not report per-unit balance.
- **Medium risk; Moderately addressed** — Concurrent cold-cache misses
  compiling identical artifacts unnecessarily. Concurrent Vulkan tests can
  reach the same content-addressed cache entry. Atomic publication and the
  concurrent cold-cache regression protect correctness, but duplicate
  compilation can still waste time and CPU.
- **High risk; Partially addressed** — Partial shared-file publication, cache
  cleanup during use, or stale locks. Normal test runs do not prune the shared
  Vulkan cache while workers use it, and atomic publication protects shared
  cache entries. Ownership records fail closed; an abandoned Windows record can
  nevertheless block conflicting runs until manual recovery.
- **Medium risk; Strongly addressed** — Per-release RetroArch limits applied
  per driver or only per invocation. The cross-process broker and tests cover
  multiple drivers and concurrent harness invocations. A bypass could launch
  competing instances of one release and contaminate results.
- **Medium risk; Strongly addressed** — Shared core save data despite unique logs
  and shader caches.
  Per-case content copies and writable-path isolation cover configured cases;
  unsupported shared installation or system paths are rejected. A missed
  writable path could still let one run alter another's inputs or state.
- **Medium risk; Partially addressed** — Nested worker pools multiplying the
  requested concurrency or build load. The harness runs its backends
  sequentially, but separate unittest, compilation, or build commands can be
  launched concurrently and are not governed by one global worker limit.
- **Medium risk; Moderately addressed** — GPU memory pressure, context startup,
  contention, and misleading timing gains. The profiled peak stayed below the
  8 GiB ceiling on the reference machine, but other GPUs and concurrent
  workloads can have less headroom; serial and worker-count overrides remain
  available.
- **High risk; Strongly addressed** — Parent aggregation hiding worker errors
  or changing expected-failure verdicts. A lost worker error or misclassified
  XFAIL could produce a false green result. The runner and harness preserve
  structured outcomes and exercise failure, skip, timeout, and expected-failure
  reporting.
- **High risk; Partially addressed** — Interruptions leaving children running or
  ownership permanently held. This is reachable during real cancellation or
  supervisor failure. The Windows cleanup race and retained abandoned records
  are documented; recovery must verify owned-process exit before clearing a
  record.
- **Medium risk; Moderately addressed** — Profiling only favorable cases,
  excluding startup costs, or mixing cache states. The profile includes
  end-to-end startup and cleanup, but RetroArch comparisons are single samples
  and librashader serial/parallel cache conditions differ. Its speedup evidence
  is workload-specific, not a general performance guarantee.
- **Low risk; Strongly addressed** — Benchmarking different source revisions,
  selectors, or device configurations. Such comparisons would weaken
  performance conclusions, but the reports identify revisions, workloads, and
  reference hardware and disclose where historical controls are not equivalent.

## Historical status

**Completed, closed, and historical (2026-12-28).** The milestones and
deliverables in this plan are complete. Future test-parallelization efforts
must use a new plan rather than reopening or extending this one.
