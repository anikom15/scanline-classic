# RetroArch compatibility evidence

Paths are below `var/retroarch-test-logs/`. Source:
`doc/RETROARCH_NIGHTLY_COMPATIBILITY.md`.

| Run | Record |
| --- | --- |
| `run-0dmv2t0b` | Nightly Vulkan format |
| `run-72_wunw6` | Nightly D3D12 format |
| `run-ywgq5n_4` | Production Vulkan preset |

The D3D12 double-output run is dropped: the shaders no longer use `double`.
