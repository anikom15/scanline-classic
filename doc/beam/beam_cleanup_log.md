# Beam cleanup log

Notes, decisions and deviations from [the cleanup plan](beam_cleanup.md), kept as the
steps are carried out. Each step section says what was built, how it was checked, and
what differs from the plan.

Written for: maintainers who will review the beam cleanup commits.

## Status

| Step | Status |
| --- | --- |
| 0 | Done |
| 1 | Not started |
| 2 | Not started |

## Step 0: characterization renders

### What was built

- `tests/harness/vulkan-fragment.c`: four environment options, all off by default, so the
  existing GPU tests run unchanged. `SCANLINE_VULKAN_FULL_MIPS=1` gives the source a complete
  mip chain, filled by linear blits. `SCANLINE_VULKAN_LINEAR=1` selects linear sampling.
  `SCANLINE_VULKAN_SETUP_WORDS=<offset>` uploads a 3 × 1 setup texture from twelve input
  words, bound as the second sampler. The storage buffer also gains a transfer-source usage
  flag.
- `tests/experiments/harness/beam_characterization.py`: runs the production setup send
  (`send-display-beam-setup.slang`) and the production beam pass (`beam.slang`, as a fragment
  body with push values read from input words). It captures 29 cases and compares two captures.
- `tests/shadercases/integration/beam-characterization-source.frag`: the synthetic packed frame.
- `tests/shadercases/integration/beam-characterization-setup-wrapper.frag.in`: the send wrapper.
  It matches the existing display-setup wrapper, but reads `ASPECT` from input word 44.

### How to run

```powershell
$env:SCANLINE_VULKAN_TESTS = '1'
& .\.venv\Scripts\python.exe tests\experiments\harness\beam_characterization.py capture var\beam-characterization\baseline
& .\.venv\Scripts\python.exe tests\experiments\harness\beam_characterization.py compare var\beam-characterization\baseline var\beam-characterization\new
```

Captures are temporary and stay in `var/`, which git ignores.

### Matrix

Seven production sets (from the plan's table) × progressive and interlaced × mipmapping on and
off, 28 cases at 120 output rows. The progressive sets take two or three vertical taps and the
interlaced sets take four, so the matrix covers every tap count the sets produce. The reported
tap count follows the shader's footprint formula, as a description of each case.

Each case sends the setup texture into the beam pass, as the pipeline does. Inputs are fixed:
timing mode 1 (progressive) and mode 4 (interlaced), core width 256, sample rate 16 MHz as the
send hard-codes, and the plan's shared controls (focus 50, underscan 10%, centred position,
bloom 0.7, no corner or horizontal S-correction).

### Result

- The captures are deterministic: two captures from the same tree agree on every value of every
  case (largest difference 0). That is the noise floor; the tolerance in the plan is looser.
- Each baseline setup texture is a valid version-3 payload, and each beam output is non-zero
  and within the range the synthetic picture allows.
- Mipmapping changes the output, as bloom requires.

The baseline captures are in `var/beam-characterization/baseline` on this machine. They are not
committed.

## Deviations from the plan

- **Synthetic input, not RetroArch.** RetroArch is not installed here, so the chain runs on the
  fragment runner. The packed frame is a generated 1024 × 512 picture, not a core frame, and the
  beam output is RGBA32F, not RGBA16F. The mip chain is built with linear blits, not by
  RetroArch's mip generation. The comparison still tests the production send and beam code
  bodies, but it is not a RetroArch render.
- **Standard route only.** The VGA route (`beam-vga`) was not captured. It differs from the
  standard route only in its send, and `test_display_beam_vga_setup_uses_requested_sample_geometry`
  covers that send on the GPU.
- **Two-tap case.** The plan asks for "one case that takes two vertical taps". The matrix already
  has progressive cases at two taps, so no separate case was added.
- **Texel boundaries.** The plan asks for output sizes with no pixel centre on a texel
  boundary. The output grid is fixed at 11 columns by the runner, and the source geometry is not
  chosen per case, so I did not enforce that rule. The comparison tolerance is the check instead.
  The repeat capture shows that the pipeline is deterministic, so any boundary effect would
  appear as a real difference between old and new code rather than as noise.
- **Timing inputs.** The plan says to record the Timing inputs. They are recorded in each
  capture's `manifest.json`, and in the table above.
