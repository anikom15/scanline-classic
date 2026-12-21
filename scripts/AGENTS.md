# Script guidance

Scripts generate shader data, lint shader sources, or support the build. Follow
Python's established conventions (including PEP 8 and standard-library idioms)
and the workflow in `CONTRIBUTING.md`. Where Python conventions do not decide,
prefer established GNU/Linux command-line conventions while preserving
cross-platform operation and existing interfaces.

- Keep generators deterministic and validate input data before emitting output.
  Report invalid input and subprocess failures clearly; do not silently
  substitute success-shaped defaults.
- Keep generated files in the caller-selected build output directory. Update
  the generator and its IDE-only shader prototype together when a generated
  shader API changes.
- Keep build orchestration compatible with the vendored PresetGen CLI and
  schemas. `build.py` may invoke preset generation concurrently, so do not
  introduce unsafe shared mutable state.
- Document nontrivial functions with concise docstrings covering purpose,
  meaningful arguments, return values, and side effects where relevant.
- After changing shader linting or generator behavior, run the focused Python
  test discovery if relevant tests exist, then run the applicable shader lint
  or build command from the repository root.

See `doc/filter_taps.md` and `doc/TIMING_PROFILES_PLAN.md` for generator
contracts.
