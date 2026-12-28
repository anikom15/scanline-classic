# Test guidance

CI uses Python `unittest` discovery with the pattern `test_*.py`; add tests in
that framework unless the behavior requires another established harness.

- Add focused regression coverage for changed behavior and meaningful edge
  cases. Assert observable results, not source text or implementation details.
- Use independent expected values; for timing behavior, treat
  `presetdata/timing-profiles.json` as the source of truth rather than generated
  shader output.
- Select the smallest relevant regression tests first; broaden coverage when
  the change or results justify it. Use `doc/VULKAN_SHADER_TEST_PLAN.md` for
  coverage priorities when working on that plan.
- When isolated shader compilation is relevant, use the single-shader harness;
  use preset compilation for integration. Keep one harness per source `.slang`
  with structural stubs only. See `CONTRIBUTING.md` for commands and limits.
- Do not claim GPU validation from CPU-side tests. State required tools and run
  the test command that covers the changed files.

See `CONTRIBUTING.md` for test discovery and validation commands, and
`doc/TIMING_PROFILES_PLAN.md` for timing semantics.
