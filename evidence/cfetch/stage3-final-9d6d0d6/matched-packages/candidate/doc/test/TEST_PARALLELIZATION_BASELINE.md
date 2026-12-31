# Milestone 1 test parallelization baseline

## Source and environment

- Revision: `eb86c7b4737b5f495f87fcc7cff920ab46ee9931`
- Python: CPython 3.14.2
- CPU: Intel Core i5-14600KF
- RAM: 31.8 GB
- GPU: NVIDIA GeForce RTX 4060 Ti
- GPU memory: 16,380 MiB
- NVIDIA driver: 32.0.16.2147 / Vulkan 621.47.0.0
- OS: Windows 10 22H2, build 19045
- Vulkan API: 1.4.370 instance; automatic selection chose the sole eligible
  device, NVIDIA GeForce RTX 4060 Ti (index 0)
- glslang: 16.7.0
- SPIR-V Tools: 2026.5
- GCC: 16.2.0
- Dedicated interpreter: `var/test-baseline-venv/Scripts/python.exe`
- PresetGen submodule: initialized at `c6e69606f4f3eded603e4626a11d82868b3b6f59`
- librashader submodule: initialized at `b530857b45d1193c6d5bbfb90e50371cd280964f`
- RetroArch stable: 1.22.2, Git `69a4f0e`; nightly: 1.22.2, Git `8c8e8d6`
- librashader CLI: 0.12.1, built from the pinned submodule with Rust 1.101.0
- Source tree: the revision above plus the uncommitted Milestone 1 recorder,
  Vulkan cache override, and tests; no production shaders were modified.

## Workload manifest

The exact selectors and lane definitions are recorded in
[TEST_PARALLELIZATION_WORKLOADS.json](TEST_PARALLELIZATION_WORKLOADS.json).
The baseline runner is [test_parallelization_baseline.py](../../scripts/test_parallelization_baseline.py).
The manifest uses current test IDs; the recorded results retain their original
IDs. See the [ID mapping](TEST_PARALLELIZATION_ID_MAPPING.md).

## Serial observations

All timings below are serial end-to-end process wall time in seconds.

| Workload | Cache | Trial 1 | Trial 2 | Trial 3 | Median |
| --- | --- | ---: | ---: | ---: | ---: |
| CPU generators | uncontrolled | 0.211273 | 0.200199 | 0.200725 | 0.200725 |
| CPU RetroArch harness | uncontrolled | 0.884151 | 1.011698 | 0.930498 | 0.930498 |
| GPU compute profile lookup | test cache warm | 0.539444 | 0.555701 | 0.562889 | 0.555701 |
| GPU compute profile lookup | test cache cold | 0.889399 | 0.864280 | 0.963393 | 0.889399 |
| GPU fragment timing transport | test cache warm | 2.068924 | 2.115484 | 2.232583 | 2.115484 |
| GPU fragment timing transport | test cache cold | 3.165829 | 3.128448 | 3.319495 | 3.165829 |
| Stable RetroArch Vulkan | per-case empty shader cache | 5.732609 | — | — | — |
| Nightly RetroArch Vulkan | per-case empty shader cache | 2.336889 | — | — | — |
| librashader Vulkan 32-case matrix | uncontrolled | 31.392751 | — | — | — |

All samples above passed. CPU and GPU selectors, compilation case identities,
verdicts, full captured output, and return codes are retained in
[serial results](TEST_PARALLELIZATION_SERIAL_WARM.json),
[cold compute](TEST_PARALLELIZATION_COMPUTE_COLD.json), and
[cold fragment](TEST_PARALLELIZATION_FRAGMENT_COLD.json). RetroArch's two
selected cases passed; all 32 librashader Vulkan cases passed. Earlier result
files in this directory are superseded and are not this baseline. Paths inside
captured result JSON reflect their original locations at collection time.

Cold GPU trials each use a fresh, uniquely created cache below
`var/test-baselines/`. Warm GPU trials use another fresh cache, populated by an
untimed successful run before sampling. The recorder deletes only its own
temporary cache on exit; it never clears a pre-existing cache. These conditions
describe the test harness cache only: OS and driver caches were not controlled.
RetroArch retains its existing empty per-case shader cache; its other caches
and librashader caches were not controlled. No cold compilation claim is made.
Use these serial samples as the reference controls for future comparisons.
Unrelated GPU activity was not independently monitored; disclose this limitation
when reporting comparisons and avoid concurrent GPU work in future measurements.

## D3D12 serial reference

The earlier serial librashader D3D12 run for `consumer/sfc_snes.slangp`
completed all 32 cases successfully. A subsequent repeated matrix exceeded the
available window and was stopped; no further intermediate D3D12 run is required.
Use the completed run as the D3D12 serial baseline. Its per-case elapsed times
sum to 386.628848 seconds; this sum is not an end-to-end wall time and must not
be compared to one. The final gate still requires comprehensive D3D12
validation. Cache conditions and unrelated GPU activity were not independently
monitored.

The following case times, in seconds, come from the retained
`var/librashader-test-runs/run-23qg6ukd/` timing sidecars. All cases passed;
the run directory and full logs are worktree-local, ignored resources.

| Input size | NTSC | PAL | PAL-M | PAL-N |
| --- | ---: | ---: | ---: | ---: |
| 256x224 | 12.072413 | 12.050392 | 12.237768 | 12.063884 |
| 256x239 | 12.433924 | 12.340771 | 11.968043 | 12.609403 |
| 512x224 | 11.981522 | 11.908458 | 12.416608 | 12.260236 |
| 512x239 | 12.052855 | 11.945121 | 12.142989 | 11.974870 |
| 256x448 | 12.125105 | 11.964369 | 11.798451 | 11.867254 |
| 256x478 | 12.144985 | 12.235285 | 11.925349 | 12.215412 |
| 512x448 | 12.017511 | 12.015939 | 11.946632 | 12.280478 |
| 512x478 | 11.912314 | 12.141335 | 11.786551 | 11.792622 |

## Coverage inventory

Discovery inventory and per-unit outcomes are in
[TEST_PARALLELIZATION_INVENTORY.json](TEST_PARALLELIZATION_INVENTORY.json).
The inventory run used the worktree-owned CPython dedicated interpreter. It
recorded 315 discovered test IDs: 148 passed, 167 skipped, no failures, and no
import/environment errors.

The inventory has GPU execution disabled; its 167 GPU skips are deliberate.
The separate GPU workload samples enable `SCANLINE_VULKAN_TESTS=1`. D3D12
validation is deferred until the final gate. One compilation sample cannot
establish a reliable speedup, and no concurrency recommendation is made here.

## Reproduction

The worktree-local RetroArch configuration points to the supplied SFC core and
content. Set up Python, Vulkan SDK, the documented librashader build, and the
generated presets first. In PowerShell from the repository root, use the same
interpreter for the recorder and child tests:

```powershell
$env:VULKAN_SDK = "C:\VulkanSDK\1.4.370.0"
$env:PATH = "$PWD\var\test-baseline-venv\Scripts;$env:VULKAN_SDK\Bin;C:\msys64\clang64\bin;C:\msys64\mingw64\bin;$env:PATH"
& .\var\test-baseline-venv\Scripts\python.exe scripts\test_parallelization_baseline.py --inventory doc\test\TEST_PARALLELIZATION_INVENTORY.json --results doc\test\TEST_PARALLELIZATION_SERIAL_WARM.json --cache-condition warm
& .\var\test-baseline-venv\Scripts\python.exe scripts\test_parallelization_baseline.py --results doc\test\TEST_PARALLELIZATION_COMPUTE_COLD.json --workload gpu-compute-consumer --cache-condition cold
& .\var\test-baseline-venv\Scripts\python.exe scripts\test_parallelization_baseline.py --results doc\test\TEST_PARALLELIZATION_FRAGMENT_COLD.json --workload gpu-fragment-timing --cache-condition cold
```

Run these commands serially with no unrelated GPU work. The baseline uses
three unittest trials and one compilation trial per workload. Full unittest
inventory IDs include the baseline recorder tests, so later splits must compare
against this exact inventory and account for any subsequent test additions.
