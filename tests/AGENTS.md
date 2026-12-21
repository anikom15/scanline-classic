# Test guidance

Check the current `tests/` tree before relying on a particular suite, helper, or
external tool. CI uses Python `unittest` discovery with the pattern
`test_*.py`; add tests in that framework unless the behavior requires another
established harness.

- Add focused regression coverage for changed behavior and meaningful edge
  cases. Assert observable results, not source text or implementation details.
- Use independent expected values; for timing behavior, treat
  `presetdata/timing-profiles.json` as the source of truth rather than generated
  shader output.
- Follow the coverage priorities in `doc/VULKAN_SHADER_TEST_PLAN.md`: nightly
  compilation parity, stable compilation parity, legacy-to-send contract
  migration, timing, pure functions, precomputation procedures, render
  procedures, and other coverage. Where harnesses exist, target RetroArch Vulkan
  on stable and nightly, and D3D12 on Windows.
- For shader development, generate and compile the single-shader harness from
  `tests/presetdata/shaders.json` first; use preset compilation for integration.
  Keep one harness per source `.slang`, with only structural stubs and no
  functional chains. See `CONTRIBUTING.md` for commands and limitations.
- Do not claim GPU validation from CPU-side tests. State required tools and run
  the test command that covers the changed files.

See `CONTRIBUTING.md` for test discovery and validation commands, and
`doc/TIMING_PROFILES_PLAN.md` for timing semantics.
