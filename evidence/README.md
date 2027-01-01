# Evidence

Frozen copies of the artifacts `doc/` cites that still describe the current
implementation. Older references in `doc/` to other `var/` paths are history
and were not preserved.

## Layout

`evidence/<subject>/<path below var/>`. For example,
`var/retroarch-test-logs/run-ywgq5n_4/` for RetroArch compatibility becomes
`evidence/retroarch/retroarch-test-logs/run-ywgq5n_4/`.

| Subject | Inventory | Citing documents |
| --- | --- | --- |
| Arcade General | [arcade](arcade/INVENTORY.md) | `doc/jamma/step-4-sd-presets.md`, `doc/jamma/step-5-medium-presets.md`, `doc/jamma/step-6-high-presets.md` |
| Contract fetch | [cfetch](cfetch/INVENTORY.md) | `doc/cfetch/` |
| Pseudo64 | [p64](p64/INVENTORY.md) | `doc/p64/` |
| Timing API | [timing](timing/INVENTORY.md) | `doc/TIMING_API_COMPILATION_PLAN.md` |
| RetroArch compatibility | [retroarch](retroarch/INVENTORY.md) | `doc/RETROARCH_NIGHTLY_COMPATIBILITY.md` |

## Hashes and archive

- [sources.json](sources.json) lists what is collected from `var/`.
- `MANIFEST.sha256` holds the SHA-256 of every preserved file.
- Rendered PNGs under `stage5-librashader-rerun/` and librashader run
  directories are not tracked in git. They
  are kept in `evidence-archive.zip` (about 11.9 GB, at the repository root,
  also untracked), which holds every file in the manifest.
- `ARCHIVE.sha256` holds the hash of that ZIP.

`var/` may be purged. `collect` keeps the recorded copy of any file whose original is gone, after
checking it against the manifest. To drop a file from the evidence, remove it from `sources.json`.

**Store the ZIP somewhere durable.** Without it the untracked PNGs cannot be
recovered. It exceeds the 2 GiB per-file limit of GitHub release assets, so
use other storage or split it. Restoring it needs about 12 GB of free space.

```text
python evidence/archive.py verify
python evidence/archive.py restore --archive <path to ZIP>
python evidence/archive.py pack
python evidence/archive.py collect --source <path to var>
```

`restore` checks the ZIP hash and each file hash, and does not replace a changed
file without `--force`. `pack` is reproducible: unchanged files give the same
ZIP hash. `collect` exits nonzero when a listed source has no files.

Exclude virtual environments, shader and Vulkan caches, and `__pycache__`.

`scripts/lint_py.py` skips the subject folders, so frozen scripts stay as they
were. It still checks `archive.py`.

The evidence block must stay at the end of the root `.gitignore` so that logs
and other normally ignored names remain tracked.

## Cited but missing

These could not be preserved.

| Citing document | Missing item |
| --- | --- |
| `doc/LIBRASHADER_COMPATIBILITY.md` | All `var\librashader-poc\` outputs (the directory is empty) and `var\sync-fragment.hlsl`, `.dxil` |
| `doc/test/TEST_PARALLELIZATION_BASELINE.md` | `librashader-test-runs/run-23qg6ukd/`, `test-baselines/` |
| `doc/test/TEST_PARALLELIZATION_PROFILE.md` | `librashader-test-runs/run-0paawm38/`, `milestone5-*` directories |
| `doc/test/TEST_PARALLELIZATION_SERIAL_WARM.json` | Run logs in Windows temporary directories |

The tracked JSON and Markdown in `doc/test/` are the surviving record of the
test parallelization results.
