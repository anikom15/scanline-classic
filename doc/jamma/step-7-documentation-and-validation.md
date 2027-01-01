# Step 7: Documentation and final validation

Status: done, with one check deferred. The documentation and every automated check are done. The
vertical game was checked on a real core with Vulkan. The D3D12 real-core check is deferred for
further investigation; see [Deferred](#deferred).

## Documentation

- [TIMING_PROFILES_PLAN.md](../TIMING_PROFILES_PLAN.md): profile 0 is Arcade General, sent by
  `send-arcade-timing.slang`. Replaced the "reserved, not sent yet" and "writes no timing until it
  is sent" text in the status, the mode and sync notes, and the migration list.
- [PARAMETERS.md](../PARAMETERS.md): `TIMING_PROFILE` and `TIMING_MODE` describe profile 0 and the
  forced classes. Added `ARCADE_MONITOR` and `ARCADE_INTERLACE`, which were not documented.
- [filter_taps.md](../filter_taps.md): new section on the arcade display domains: the working and
  output rates, the ratios, the cutoffs, the 143-tap cap, and the output texture sizes. The tap cap
  is generated at the 32 MHz reference. The medium and high pipelines run above it, as the
  document already allows.
- [CONTRACT_FETCH_API.md](../cfetch/CONTRACT_FETCH_API.md): profile 0 is written only by the arcade
  send. The catalog send writes no valid texture for it.
- [README.md](../../README.md): a section on the five `arcade/jamma-*` presets, the monitor
  choice, the content classes, and the known limits, for users.
- [NEWS](../../NEWS): a Version 11.0 entry. It lists the new presets and the profile 0
  compatibility break. Custom presets with `TIMING_PROFILE` 0 show the diagnostic color.
- [TODO.md](../../TODO.md): removed the Arcade General section.
- `shaders/menus/parameters/maa-sys-timing.inc`: the `TIMING_PROFILE` label said "pending". It now
  reads "0 Arcade General, see docs". This label is UI text only.

## Checks

| Check | Command | Result |
| --- | --- | --- |
| Python lint | `python scripts/lint_py.py` | Pass: 105 files |
| Shader lint, strict | `python scripts/lint_shaders.py --strict-structure` | Pass: 235 files |
| Distribution build | `python build.py` | Pass, run after the last edit |
| Trim build | `python build-trim.py` | Pass, run after the last edit |
| Full suite with Vulkan | `SCANLINE_VULKAN_TESTS=1 python scripts/run_unittests.py` | 524 run, 0 failed, 1 skipped (MSYS platform check) |
| RetroArch, every configured case | `python tests/harness/compile-retroarch.py` | Pass: 276 of 276, stable and nightly, Vulkan and D3D12 |
| librashader, every configured case | `python tests/harness/compile-retroarch.py --backend librashader` | Pass: 2700 of 2700 |

The full suite was run twice: once before the final menu label edit, and once after it, with the
same result.

### Librashader

The first librashader run of the JAMMA system failed on all 290 cases with exit code 3221225781
(0xC0000135, a DLL not found). It passed once the MSYS2 CLANG64 and MINGW64 `bin` folders and the
cargo folder were on `PATH`, as CONTRIBUTING describes. The failure was the environment, not the
presets. Every later librashader run used that `PATH`.

## Vertical game

- **Vulkan, real core:** 1942 on FB Neo, rotated vertical content. The measured picture aspect
  was 3:4, the correct ratio for the rotated raster. Reported by the user.
- The librashader rotated fixture captures (`aspect_3x4_rotated`, 10 of the 290 JAMMA cases) are
  separate renders, not real-core runs.

## Deferred

- **D3D12 real-core vertical check.** Not run. The D3D12 driver sizes viewport-scaled passes
  differently from Vulkan (see step 4, Rotation). The team suspects an upstream RetroArch D3D12
  bug, not this preset. It needs its own investigation and is not a blocker for closing this
  plan.
