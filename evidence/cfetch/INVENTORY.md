# Contract fetch evidence

Paths are below `var/`. Sources: `CONTRACT_FETCH_BASELINE.md` (BL),
`CONTRACT_FETCH_MIGRATION_EVIDENCE.md` (ME),
`CONTRACT_FETCH_LEGACY_REMOVAL_INVENTORY.md` (LR), and
`CONTRACT_FETCH_STAGE5_STEP2_GATES.json` (GATES), all in `doc/cfetch/`.

## Preserved

| Record | Paths |
| --- | --- |
| Final Stage 3 gate: packages, runner, comparison JSON, pair logs | `stage3-final-9d6d0d6/` |
| Final Stage 3 gate: test, RetroArch and runner logs | `stage3-final-9d6d0d6-{unittest-final,retroarch,matrix-runner}.log` |
| Final Stage 3 gate: job manifest read by the runner | `stage3-system-verified/comparison-manifest.json` |
| Stage 4 matched pairs (ME): PNGs, comparison sidecars, render logs | the 39 `librashader-test-runs/` directories listed in [sources.json](../sources.json) |
| Stage 5 samples (ME) | `stage5-librashader-rerun/`, `retroarch-test-logs/run-plp3x9vs/` |
| Stage 5 step 2 gate logs (LR, GATES) | `stage5-step2-{baseline-transport,g1step3,g1step3-other,g1step3-setup}.log`, `stage5-step2-{review-unittest,review-lint,review2-unittest,review2-unittest-fixed}.log` |

## Dropped

Earlier per-family runs and packages, the baseline comparisons against removed
`-send` routes, and the step 2 source trees. They describe intermediate
revisions.

## Re-running the final gate

`run-matrix.py` expects its original `var/` layout, so copy
`stage3-final-9d6d0d6/` and `stage3-system-verified/` back below `var/` first.
It also needs the tracked harness and `tests/share/pixmaps/` at the recorded
revision, and the librashader CLI and MSYS2 toolchain, which are not preserved.
