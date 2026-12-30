# Historical Exact-Rate Width Proposals

These proposals describe the former binary64 exact-rate width contract, not
the current adjusted binary32-width contract. Their counterexamples do not
establish priorities for adjusted widths.

| Former operation | Proposal and evidence |
| --- | --- |
| Working width | Priority 6 bounded limb production; direct FP32, rounded-factor reassociation and one split-clock quotient were rejected for the old contract. See the [working-width resolution](PSEUDO64_STAGE4_PRIORITY_WIDTH.md#working-width-priority-resolution). |
| Positive-rate output width | Priority 6 bounded limb production; direct FP32 demotion failed 21 of 24 old SD controls. See [display-width controls](PSEUDO64_STAGE4_WIDTH_CONSUMERS.md#display-width-and-filter-ratio-priority-controls). |
| Packed-width transport | Priority 3 three-component encoding and exact decoding; narrowing the former binary64 input lost information. See the [decoder resolution](PSEUDO64_STAGE4_PRIORITY_WIDTH.md#canonical-width-decoder-resolution). Pack and unpack have been removed. |
| Non-pixel raster and profile storage | Priority 6 limb candidates used the former exact-rate width and factors. Their counterexamples do not select a method under adjusted widths. See [raster controls](PSEUDO64_STAGE4_RASTER.md#non-pixel-working-rate-raster-controls) and [storage controls](PSEUDO64_STAGE4_STORAGE_CLAMP.md#real-preset-storage-priorities-and-production-rounding-fix). |
| Mode-zero uniform field length | A priority 5 bounded integer proposal and lower-priority counterexamples used the former width. The only consumer was the out-of-scope profile-0 storage fallback; both interface and experimental fixtures have been removed. |
| SD half-width and filter Delta | Old-width narrowing and direct division were rejected by sampled controls; these findings do not apply to adjusted scalar widths. See [display controls](PSEUDO64_STAGE4_WIDTH_CONSUMERS.md#display-width-and-filter-ratio-priority-controls) and [IQ controls](PSEUDO64_STAGE4_WIDTH_CONSUMERS.md#iq-noise-width-scaling). |
| Approximate MHz pixel clock and compact MHz carrier ticks | Considered but not selected: retain the existing priority-3 exact clock and carrier representations. See the [MHz clock study](PSEUDO64_STAGE4_PRIORITY_LOOKUPS.md#approximate-binary32-mhz-clock-alternative) and [compact tick study](PSEUDO64_STAGE4_PRIORITY_LOOKUPS.md#compact-mhz-carrier-ticks). |

Preserve these studies as evidence for their stated domains; neither the
obsolete transport nor an old counterexample justifies new P64 use.
