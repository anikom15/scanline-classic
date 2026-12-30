# Test parallelization profile

## Summary

The initial profile was recorded on 2026-12-28 at source revision `3490df6`;
the worker-count refinement below used the same reference machine and workload
scope. The reference machine is a
Windows 10 Pro system with an Intel Core i5-14600KF (14 cores/20 logical
processors), 31.8 GiB RAM, and an NVIDIA GeForce RTX 4060 Ti (16,380 MiB,
driver 621.47). The effective VRAM ceiling for all decisions here is 8 GiB,
not the card's full capacity. Python was CPython 3.14.2, Vulkan SDK 1.4.370.0,
glslang 16.7.0, SPIR-V Tools 2026.5, GCC 16.2.0, RetroArch stable and nightly
1.22.2, and the pinned librashader CLI 0.12.1.

The parallel settings met the plan's 10% wall-time gate for the measured
workloads. The process-isolated unittest runner defaults to three workers for
CPU-only runs and six when Vulkan tests are opted in. Three is within 0.5% of
the fastest CPU-only median at four workers. RetroArch defaults to its two
release lanes for all
configured content. Librashader defaults to five workers where cache isolation
is supported.
`-j 1`, `--serial-releases`, and `--librashader-workers 1` retain explicit
serial fallbacks.

The follow-up below selected six Vulkan workers after fixing crash detection.
Its three clean post-fix trials were accepted without additional confirmation
runs. Librashader's five-worker D3D12 default has now passed its complete
selected matrix.

## Measurements

### Unittest runner

The fixed CPU workload was full unittest discovery through
`scripts/run_unittests.py`, with `SCANLINE_VULKAN_TESTS` unset. Each run
discovered 353 tests in 39 work units; 168 GPU tests and one MSYS/Cygwin check
were skipped, with no failures. Timed wall values include process launch,
discovery, dispatch, reporting, and cleanup.

| Workers | Trial wall times (s) | Median (s) | Reduction vs. serial |
| ---: | --- | ---: | ---: |
| 1 | 25.861, 26.265, 26.606 | 26.265 | — |
| 2 | 15.335, 15.311, 15.493 | 15.335 | 41.6% |
| 4 | 12.124, 12.464, 12.103 | 12.124 | 53.9% |

The required five-run confirmation at four workers measured 12.077, 12.176,
11.850, 12.147, and 12.228 seconds (12.147-second median). Its serial control
was 26.209 seconds, a 53.7% wall-time reduction. All confirmation runs passed.
Four workers were the initial CPU-only recommendation; two were originally
retained as a conservative shared CPU/GPU default. The independent GPU default
and the CPU refinement below supersede that rationale.

One exploratory serial run before the fixture adjustment below failed
`test_worker_crash_reaps_other_workers`. The test used a finite sleep for the
worker that should be reaped, which could finish under system scheduling
pressure before cleanup was observed. The fixture now blocks until terminated,
records its PID, and verifies that process has exited. The focused regression
passed ten consecutive repetitions.

#### CPU-only worker-count refinement

The current fixed full-discovery workload contains 355 tests in 39 work units,
with `SCANLINE_VULKAN_TESTS` unset. All 26 trials passed with zero failures or
worker errors, 168 GPU-test skips, and the single expected platform skip.
Each candidate used the same source, interpreter, and full inventory. Runs were
sequential in varied worker-count order; wall times include discovery, process
launch, reporting, and cleanup. No GPU profiles or serial baseline were rerun.

| Workers | Trial wall times (s) | Median (s) |
| ---: | --- | ---: |
| 2 | 15.390, 15.421, 15.432 | 15.421 |
| 3 | 14.141, 14.243, 14.261, 14.737, 14.481 | 14.261 |
| 4 | 14.120, 14.376, 14.193 | 14.193 |
| 5 | 14.007, 14.269, 14.234 | 14.234 |
| 6 | 14.288, 14.156, 14.267 | 14.267 |
| 8 | 14.338, 14.225, 14.461 | 14.338 |
| 10 | 14.160, 14.584, 14.352 | 14.352 |
| 12 | 14.566, 14.407, 14.543 | 14.543 |

Four workers have the fastest median, but three is only 0.5% slower and is the
lowest count within the 5% selection threshold (14.902 seconds). Three's
five-run median is 7.5% faster than the current two-worker median. Counts five
through twelve show no useful median improvement, so no higher-count expansion
was needed. The CPU-only default is now three; Vulkan remains six and
librashader remains five, with explicit serial overrides retained.

The earlier CPU measurements used 353 tests and predate the crash-fixture and
scheduler fixes. Their 12.124-second four-worker median is historical evidence,
not an equivalent current control. No new serial speedup, baseline CPU/RAM
comparison, or per-test latency comparison is claimed. Current worker-count
selection uses only the comparable trials above.

Exact commands were `python scripts/run_unittests.py -j N`, using
`var/milestone3-venv/Scripts/python.exe`, for
`N = 2, 3, 4, 5, 6, 8, 10, 12`. Three ran five times; all other counts ran
three times. Raw outputs and the wall-time/verdict CSV are retained under
`var/milestone5-cpu-worker-tuning/`.

### Vulkan unittest workload

The fixed warm-cache workload contained two mapped test IDs:

- `shader_tests.consumer_precision.test_consumer_storage_raster.VulkanConsumerPrecisionTests.test_profile_integer_lookups`
- `shader_tests.timing_texture.test_timing_texture_transport.VulkanTimingTextureTests.test_profile_send_matches_legacy_and_phase_reference`

Each setting ran three times against a dedicated prewarmed
`SCANLINE_VULKAN_CACHE`. The runner found two independent work units, so four
configured workers could not exceed two active workers.

| Workers | Trial wall times (s) | Median (s) | Reduction vs. serial | Peak total VRAM |
| ---: | --- | ---: | ---: | ---: |
| 1 | 3.326, 3.892, 3.348 | 3.348 | — | 1,889 MiB |
| 2 | 2.794, 2.774, 2.777 | 2.777 | 17.1% | 1,986 MiB |
| 4 | 2.815, 2.783, 2.793 | 2.793 | 16.6% | 1,908 MiB |

Two workers are the lowest setting within 5% of the fastest sample. The full
GPU-enabled test inventory then passed at two workers: 353 tests, 39 work units,
zero failures or worker errors, and the single expected MSYS/Cygwin platform
skip. Its sampled peak total VRAM was 1,982 MiB.

#### Five-run two-worker confirmation

The same two IDs then ran against the cache prewarmed by the full Vulkan suite.
The serial control passed both tests in 3.840 seconds. Five two-worker runs also
passed both tests; externally timed wall values were 3.359, 3.296, 3.328, 3.350,
and 3.333 seconds (3.333-second median), 13.2% below the single serial control.
This supports the two-worker setting, but the comparison has only one serial
control.

After explicit authorization, a targeted process lookup found GPU monitor PID
66024 was no longer running, so no stop was necessary. The prior trial
outcomes file remains unverified; the results above were captured directly
from test invocations. Since the process was absent only at the later check,
its status during those earlier trials and any impact remain unknown.

#### Full Vulkan-suite worker-count refinement

The fixed full-suite inventory contains 355 tests in 39 work units, including
the opt-in Vulkan tests. The cache was held at the same dedicated warm location
for each run. The table includes clean full-suite trials only; reported VRAM is
the peak device-wide sample for that worker count.

| Workers | Clean-trial wall times (s) | Median (s) | Reduction vs. 1 worker | Peak total VRAM |
| ---: | --- | ---: | ---: | ---: |
| 1 | 361.708 | 361.708 | — | 1,910 MiB |
| 2 | 194.415 | 194.415 | 46.3% | 1,907 MiB |
| 3 | 134.886 | 134.886 | 62.7% | 1,934 MiB |
| 4 | 121.407, 119.139 | 120.273 | 66.8% | 1,943 MiB |
| 5 | 106.682, 105.657, 107.831 | 106.682 | 70.5% | 1,879 MiB |
| 6 | 101.691, 99.468, 99.421, 101.709 | 100.580 | 72.2% | 1,927 MiB |
| 7 | 99.395 (one clean trial) | — | — | 1,855 MiB |
| 8 | 104.930, 100.489 | 102.710 | 71.6% | 1,976 MiB |

At this earlier profiling stage, five workers were the highest setting whose
repeated full-suite trials all passed. The then-final run used the
Vulkan-dependent default without `-j`: 355 tests
passed in 106.02 seconds (external wall 107.831 seconds), with one expected
platform skip and 1,852 MiB peak total VRAM. The selected two-test
microbenchmark above cannot distinguish more than two active workers; this
full-suite workload was the basis for the earlier five-worker default.

Six workers had faster clean samples, but exploratory runs at six through eight
workers were not uniformly clean: failures occurred in the worker-cleanup
regression and a Windows harness lock-release test. Failed timings are excluded
from recommendations. The then-current default-five full suite passed, and seven
workers in particular are not recommended from one clean sample plus a failed
repeat.

#### Follow-up after crash-detection repair

Only worker counts above five were measured; no serial controls, lower-worker
measurements, or librashader Vulkan measurements were rerun. The full inventory
remained 355 tests in 39 units with the same dedicated warm cache,
`var/milestone5-verify-vulkan-cache`. Each accepted run passed with zero failures,
worker errors, or timeouts and the single expected platform skip.

An initial seven-worker repeat exposed another crash-reaping timeout. Diagnostic
thread dumps showed the executor manager waiting for worker notifications and
the scheduler waiting for futures. External termination of a confirmed worker
also reproduced the timeout, so replacing the fixture's finite sleep alone was
insufficient. The scheduler now polls for abnormal worker exits and explicitly
terminates surviving pool workers before joining the executor. The regression
terminates a confirmed live worker externally and independently verifies that
both it and the blocked sibling have exited. Failed and diagnostic timings,
including a failure caused by global traceback instrumentation, are excluded
from the following post-fix comparisons.

| Workers | Post-fix wall times (s) | Median (s) | Reduction vs. captured 5-worker median | Peak total VRAM |
| ---: | --- | ---: | ---: | ---: |
| 6 | 100.518, 101.220, 100.334 | 100.518 | 5.8% | 1,962 MiB |
| 7 | 101.142, 101.837, 100.808 | 101.142 | 5.2% | 1,976 MiB |
| 8 | 101.332, 101.486 | 101.409 | 4.9% | 1,880 MiB |
| 10 | 101.301, 101.709, 100.850 | 101.301 | 5.0% | 1,965 MiB |
| 12 | 100.610, 100.553 | 100.581 | 5.7% | 2,023 MiB |

Six workers are the fastest observed post-fix median and the lowest count within
5% of it; counts seven through twelve produced no additional median benefit.
The six-worker median is 72.2% below the captured 361.708-second serial control.
The captured five-worker median remains 106.682 seconds. These comparisons use
the previously captured controls, not new baseline runs.

Peak sampled system CPU utilization rose from 66.1% at six workers to 92.1% at
twelve, without a throughput improvement. Minimum available system RAM across
these runs was 11,981 MiB; all device-wide VRAM samples remained below 8 GiB.
These are current resource observations, not comparisons with baseline CPU/RAM
metrics, which remain unavailable.

Additional repetitions were declined, and the completed evidence was explicitly
accepted to select six as the default without further profiling. Six has three
clean post-fix trials; eight and twelve have two each, so their medians have less
repeat evidence. No five-run six-worker confirmation is claimed. The observed
plateau and lowest-concurrency selection support six rather than increasing
concurrency further. Raw post-fix measurements and logs are retained as
`polled-j*-r*` files under
`var/milestone5-vulkan-worker-tuning/`.

Accepted commands used the profile interpreter and environment documented below:
`python scripts/run_unittests.py -j 6`, `-j 7`, and `-j 10` each passed three
times; `-j 8` and `-j 12` each passed twice. The remaining repetitions were not executed.

### RetroArch Vulkan release lanes

The SFC `consumer/sfc_snes.slangp` workload selected stable and nightly, one
case each. Both serial and parallel runs passed both cases with no XFAIL,
failure, timeout, or error.

| Mode | End-to-end wall time | Stable case | Nightly case | Peak total VRAM |
| --- | ---: | ---: | ---: | ---: |
| Serial | 8.200 s | 4.823 s | 1.052 s | 2,587 MiB |
| Two release lanes | 7.046 s | 5.234 s | 1.463 s | 2,552 MiB |

This single-sample result is 14.1% faster end-to-end and is preliminary. It
does not establish performance for other content types; release lanes are
nevertheless enabled universally, with private per-case copies of the
configured content file and `--serial-releases` as a fallback.

### librashader Vulkan matrix

The selected SFC preset expands to 32 cases: four timing modes (NTSC, PAL,
PAL-M, PAL-N) across eight input sizes (256x224, 256x239, 512x224, 512x239,
256x448, 256x478, 512x448, 512x478). Every recorded run passed all 32 cases.
This continuation repeated settings and tested additional worker counts:

| Workers | End-to-end wall times (s) | Median (s) | Reduction vs. serial median | Peak total VRAM |
| ---: | --- | ---: | ---: | ---: |
| 1 | 30.360, 29.317 | 29.839 | — | 2,056 MiB |
| 2 | 12.595, 14.701 | 13.648 | 54.3% | 2,111 MiB |
| 3 | 10.708, 11.695, 10.645, 12.772 | 11.202 | 62.5% | 2,425 MiB |
| 4 | 10.193, 11.101, 8.965, 11.037, 9.844, 12.115 | 10.615 | 64.4% | 2,685 MiB |
| 5 | 9.176, 9.307, 11.308, 9.173, 9.144 | 9.176 | 69.3% | 2,586 MiB |
| 6 | 11.213, 11.348, 8.950 | 11.213 | 62.4% | 2,698 MiB |
| 7 | 9.444, 11.233, 11.387 | 11.233 | 62.3% | 1,983 MiB |
| 8 | 10.958, 12.042, 10.816 | 10.958 | 63.3% | 2,203 MiB |

Five workers had the best repeated median, 13.6% faster than four workers on
this matrix, and are now the harness default where cache isolation is
supported. The peak device-wide VRAM sample was 2,586 MiB, below the 8 GiB
profile ceiling. Serial execution used the
shared cache, while parallel lanes used private caches that start cold, so
these cache conditions are not equivalent. Do not generalize beyond the tested
matrix.

## Recorded D3D12 gate

The previously recorded `--backend both` D3D12 gate used parallel RetroArch
release lanes and four librashader workers, sequentially (the harness completes
RetroArch before librashader). It passed 34 cases: two RetroArch cases and the
complete 32-case librashader matrix, with no XFAILs, failures, timeouts, or errors.
End-to-end wall time was 150.429 seconds. Sampled total VRAM peaked at
3,306 MiB, below the 8 GiB profile ceiling. The librashader per-case median was
14.453 seconds (13.606–19.584 seconds); these per-case times overlap and do
not sum to end-to-end wall time. No D3D12 performance comparison was made. The
no-override D3D12 run was made after parallel release lanes became the default,
but before the librashader default changed to five; it passed all 34 cases with
no XFAILs, failures, timeouts, or errors. It does not validate the current
five-worker D3D12 default, and that successful run was not repeated.

The subsequent no-override librashader-only D3D12 run used the five-worker
default and passed all 32 selected SFC timing/size cases:
`PASS=32, XFAIL=0, FAIL=0, TIMEOUT=0, ERROR=0`. Wall time was 115.397 seconds,
with 4,499 MiB peak sampled device-wide VRAM, below the effective 8 GiB limit.
All 32 PNG/log/timing outputs were retained under
`var/librashader-test-runs/run-0paawm38/`; a post-run process check found no
remaining librashader CLI processes. No D3D12 performance comparison is made:
the older four-worker gate also ran RetroArch and is not an equivalent workload.
The exact harness arguments were
`python tests/harness/compile-retroarch.py --backend librashader --system sfc --driver d3d12 --preset consumer/sfc_snes.slangp --timings --verbose`;
no `--librashader-workers` flag was supplied.

## Resource and comparison limits

NVIDIA WDDM reports per-process GPU memory as unavailable, so VRAM values above
are sampled device-wide totals, not per-test allocations. Sampling was at
sub-second intervals; the largest observed total across all workloads was
4,499 MiB. CPU load and available system RAM were observed during current runs,
but the Milestone 1 baseline contains no comparable CPU/RAM samples, so no
CPU/RAM speed comparison is reported. The baseline also has no per-test unittest
latencies; that metric is skipped. GPU and compilation comparisons use current
serial controls because the committed Milestone 1 baseline is from an older
source revision.

The desktop had variable ambient CPU/GPU activity during measurements; no
RetroArch or librashader process from another run overlapped the measured
compilation workloads. Compilation comparisons are single-sample and
preliminary. The current profile proves only these selectors, cache conditions,
and this reference machine. Use lower concurrency on smaller-memory GPUs or
slower CPUs, and reprofile before raising any worker bound.

## Post-change validation

The focused runner and harness modules passed 94 tests together at five workers
(one GPU test not requested; one platform check skipped). The worker-reaping and
concurrent lease regressions each passed ten focused repetitions.
`scripts/lint_py.py` passed for 78 Python files. The recorded CPU-only discovery
run at the default two workers passed all 355 tests with 168 GPU tests and one
platform check skipped in 13.92 seconds. The
recorded full Vulkan-enabled run at the five-worker default passed all 355
tests in 106.02 seconds, with one platform skip and 1,852 MiB sampled peak
total VRAM. These successful profile runs were not repeated after the focused
lease-index synchronization fix. The previously recorded no-override D3D12 run
passed 34/34 cases with the then-current four-worker librashader default.
The new librashader-only D3D12 run passed 32/32 cases at the five-worker default.
After the additional scheduler crash-detection fix, the focused 94-test modules
passed at six workers and all thirteen accepted full Vulkan follow-up runs
passed (three each at six, seven, and ten; two each at eight and twelve).
These validation timings are separate from the historical profile comparisons.
`python scripts/run_unittests.py -j 6 test_parallel_unittest_runner test_retroarch_harness`
passed 94 tests, `python scripts/lint_py.py` passed for 78 Python files, and
`git diff --check` passed after the continuation changes.

After the CPU default changed to three, `python scripts/run_unittests.py` with
`SCANLINE_VULKAN_TESTS` unset passed all 355 tests in 39 work units, with zero
failures/worker errors and the expected 169 skips (13.29 seconds reported by the
runner). Python lint again passed for 78 files and `git diff --check` passed.
No GPU profiles were repeated for the CPU-only default update.

## Reproduction commands

From PowerShell at the repository root, use the verified profile interpreter
and tools:

```powershell
$env:VULKAN_SDK = 'C:\VulkanSDK\1.4.370.0'
$env:PATH = "$PWD\var\milestone3-venv\Scripts;$env:VULKAN_SDK\Bin;C:\msys64\clang64\bin;C:\msys64\mingw64\bin;$env:PATH"

# CPU-only full suite at its three-worker default; use -j N to override.
Remove-Item Env:SCANLINE_VULKAN_TESTS -ErrorAction SilentlyContinue
& .\var\milestone3-venv\Scripts\python.exe scripts\run_unittests.py

# Full GPU-enabled suite at the supported default bound.
$env:SCANLINE_VULKAN_TESTS = '1'
$env:SCANLINE_VULKAN_CACHE = Join-Path $PWD 'var\milestone5-verify-vulkan-cache'
& .\var\milestone3-venv\Scripts\python.exe scripts\run_unittests.py

# Selected Vulkan pair: the full Vulkan run above prewarms this cache.
$selectors = @('-k', 'test_profile_integer_lookups', '-k', 'test_profile_send_matches_legacy_and_phase_reference')
function Measure-TestRun($Label, $Workers) {
    $watch = [System.Diagnostics.Stopwatch]::StartNew()
    & .\var\milestone3-venv\Scripts\python.exe scripts\run_unittests.py -j $Workers @selectors
    $exitCode = $LASTEXITCODE
    $watch.Stop()
    if ($exitCode -ne 0) { throw "$Label failed with exit code $exitCode" }
    '{0}: {1:N3}s' -f $Label, $watch.Elapsed.TotalSeconds
}
Measure-TestRun 'serial-control' 1
1..5 | ForEach-Object { Measure-TestRun "two-worker-$_" 2 }

# RetroArch: release lanes are the default for all content; use the explicit fallback.
& .\var\milestone3-venv\Scripts\python.exe tests\harness\compile-retroarch.py --system sfc --driver vulkan --preset consumer/sfc_snes.slangp --timings --verbose
& .\var\milestone3-venv\Scripts\python.exe tests\harness\compile-retroarch.py --system sfc --driver vulkan --preset consumer/sfc_snes.slangp --timings --verbose --serial-releases

# librashader: repeat the matrix at each worker count; sidecars retain case timings.
& .\var\milestone3-venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend librashader --system sfc --driver vulkan --preset consumer/sfc_snes.slangp --librashader-workers 5 --timings --verbose

# Current-default D3D12 gate; the recorded run above used four librashader workers.
& .\var\milestone3-venv\Scripts\python.exe tests\harness\compile-retroarch.py --backend both --system sfc --driver d3d12 --preset consumer/sfc_snes.slangp --timings --verbose
```
