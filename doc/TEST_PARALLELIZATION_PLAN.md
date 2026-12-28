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

## Existing boundaries

- Tests currently use `unittest` discovery. Retain that framework and the
  existing serial commands; see [contributor instructions](../CONTRIBUTING.md).
- [Vulkan execution](../tests/harness/vulkan_compute.py) launches native
  subprocesses and uses content-addressed caches with atomic publication.
  Review all directly used cache writers before treating parallel use as safe.
- [Compilation testing](../tests/harness/compile-retroarch.py) currently loops
  serially over RetroArch and librashader cases, with separate run directories.
- [The full build](../build.py) already runs PresetGen concurrently.
  Independent output trees may be built in parallel, but do not generate into
  the same output or rebuild a tree while tests read it.
- [Trim packaging](../build-trim.py) depends on a completed full build.
  Different output names alone do not remove that dependency.

## Milestones

Complete each correctness gate before using its results to select concurrency.
Milestones 3 and 4 can be implemented independently after milestone 1.

### 1. Establish coverage and timing baselines

1. Record the source revision, Python version, CPU, RAM, GPU, driver, OS,
   selected Vulkan device, compiler versions, and compilation backend versions.
2. Capture discovered unittest IDs, skips, outcomes, and per-unit elapsed time.
   Capture compilation case identities and outcomes, including expected failures.
3. Select fixed workloads covering CPU tests, GPU compute, GPU fragment
   readback, stable/nightly RetroArch, and librashader Vulkan/D3D12.
   Include both expensive and short cases; retain the exact selectors.
4. Run each workload serially three times for each applicable cold/warm cache
   condition. Record existing failures rather than accepting them as new behavior.
5. Record the cache condition precisely. Use only dedicated, explicitly scoped
   benchmark cache locations for cold runs; never clear another run's cache.
   Keep RetroArch's per-case empty shader cache unchanged.

**Exit:** A reproducible workload manifest, coverage inventory, serial result
baseline, and three timing samples per workload/cache condition. Missing
prerequisites or unstable baseline cases are explicitly identified; those
cases cannot support a speedup claim.

### 2. Split large tests and add bounded unittest scheduling

1. Split [consumer precision tests](../tests/test_vulkan_pseudo64_consumers.py)
   by actual dependencies and subject: storage/raster, Famicom phase/gates,
   field rates, presentation/beam, deskew/clamp, and display/bandlimit sampling.
   Split [timing texture tests](../tests/test_vulkan_timing_texture.py) where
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
3. Run three trials per candidate/cache condition in varied order. Measure
   end-to-end wall time, per-case latency, verdicts, CPU/RAM, peak GPU memory,
   and timeout/error counts. Include discovery, launch, reporting, and cleanup
   overhead rather than reporting only dispatch timestamps.
4. Choose the lowest concurrency within 5% of the fastest valid median.
   Confirm the selected setting with five repeated runs and a serial control.
   Verify the entire affected test inventory and selected compilation matrix,
   not only the short profiling subset.
5. Recommend concurrency only when median wall time improves by at least 10%
   over the serial control for the stated workload/cache condition. This is a
   project selection gate, not a predicted speedup. Otherwise retain serial
   guidance and report the measured result.
6. Document separate controls, exact commands, reference hardware/software,
   cold/warm results, and smaller-memory/slower-CPU guidance in the existing
   [contributor](../CONTRIBUTING.md),
   [Vulkan](VULKAN_SHADER_TESTING.md),
   [RetroArch](RETROARCH_COMPILATION_TESTING.md), and
   [librashader](LIBRASHADER_COMPATIBILITY_TESTING.md) instructions as applicable.
   Do not extrapolate one backend's optimum to another or promise gains on
   untested machines.

**Exit:** Five confirmation runs introduce zero new failures, skips, missing
cases, or timeouts and leave no owned processes running. Published settings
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
| Median wall time and serial/parallel speedup | Reported per workload and cache condition |
| Reference confirmation runs | 5 per recommended setting |
| Owned processes after completion/interruption | 0 |

## Traps to review before acceptance

- Windows process spawning, module imports, unittest fixtures, and mock isolation.
- A logical split duplicating tests or leaving one dominant serial work unit.
- Concurrent cold-cache misses compiling identical artifacts unnecessarily.
- Partial shared-file publication, cache cleanup during use, or stale locks.
- Per-release RetroArch limits applied per driver or only per invocation.
- Shared core save data despite unique logs and shader caches.
- Nested worker pools multiplying the requested concurrency or build load.
- GPU memory pressure, context startup, contention, and misleading timing gains.
- Parent aggregation hiding worker errors or changing expected-failure verdicts.
- Interruptions leaving children running or ownership permanently held.
- Profiling only favorable cases, excluding startup costs, or mixing cache states.
- Benchmarking different source revisions, selectors, or device configurations.

## Completion

Deliver the logical test split, bounded local controls, focused regressions,
reference measurements, and updated usage guidance. Keep the implementation
small; retain existing serial workflows and all current acceptance criteria.
If a backend cannot meet correctness or speedup gates, document that limitation
and leave its recommended operation serial rather than expanding scope.
