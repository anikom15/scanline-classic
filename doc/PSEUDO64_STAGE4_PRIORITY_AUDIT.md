# Pseudo-FP64 Stage 4: Priority Disposition Audit

Part of the [Stage 4 report](PSEUDO64_STAGE4_REPORT.md) and
[priority map](PSEUDO64_STAGE4_MAPPING.md). This is an initial re-audit of
unresolved or deferred items, not a complete disposition of the finite
representative space. Status names and the Stage 4 blocking rule are defined
in the [evaluation plan](PSEUDO64_EVALUATION_PLAN.md#bounded-priority-investigation).
The operation map remains distinct from candidate acceptance.

## Analytical screens

These screens concern exact lookup values, not consumers that require only a
binary32 result. Binary32 has 24 bits of significand precision; scaling a
finite binary32 value by an exact power of two does not add significand bits.

| Operation and representative method | Disposition and argument |
|---|---|
| Carrier ticks: return legacy mode zero's exact tick value as one binary32 value, optionally multiplied by an exact power of two | **Excluded analytically.** The required integer is `357954500000`; after removing five factors of two its odd significand needs 34 bits. One binary32 significand has only 24. Direct conversion gives `357954486272`, not the required value. This does not exclude a multi-component representation or a consumer-specific binary32 calculation. |
| Fixed pixel-clock and fixed-ratio component: return the exact fixed Hz value as one binary32 value, optionally scaled by a power of two | **Excluded analytically** for catalog modes 20 and 21. Their value `24167829` is an odd 25-bit integer; it rounds to `24167828` in binary32. This excludes the specified single-component exact lookup, not all priority-0 techniques or a consumer needing only rounded binary32. |
| Carrier-tick lookup: return only the residue modulo `357954500000` | **Excluded analytically** on the existing lookup domain: legacy mode zero returns `357954500000` ticks and generated mode 19 returns zero, but both residues are zero. Without a tag, quotient or other information, that method cannot reconstruct both exact outputs. Other moduli, tagged methods and multi-component representations are not excluded. |
| Generated exact lookup: compensate the rounding error of a sum already present in the lookup expression | **Inapplicable** to the source lookup itself: it selects a stored constant or invalid result and contains no such sum to compensate. This does not rule out compensated arithmetic introduced by a different representation or a downstream calculation. |

The current 23-mode catalog and legacy value are documented in the
[lookup evidence](PSEUDO64_STAGE4_FIELD_PHASE.md#generated-carrier-and-ratio-components);
the fixed clock comes from the timing profile JSON. These arguments do not
establish full-domain behavior or GPU acceptance for any replacement.

## Unresolved entry progress

The [operation-level map](PSEUDO64_STAGE4_MAPPING.md) has **19 unresolved
entries out of 47**. Resolve these first. Each row below partitions that
count by map entry, not by line, method or caller. Other provisional entries
and acceptance work may still block completion after this count reaches zero.
Eight additional entries explicitly retain provisional priorities with
deferred alternatives; they are tracked separately and remain Stage 4
blockers. Two of these were previously unresolved lookup entries: existing
GPU comparisons support precomputed priority-3 proposals for the catalog,
legacy and invalid cases, not full consumer acceptance or a proven minimum.

Resolve each entry over the relevant real-preset domains, including their
reachable runtime configurations, rather than all conceivable inputs. For a
packaged shader without an associated preset, define its domain explicitly:
the Famicom shader evaluation uses SFC modes 1-4. Its sampled gate and phase
results are evidence for, not exhaustive coverage of, that domain.

| Unresolved entry group | Remaining |
|---|---:|
| Width pack; width unpack | 2 |
| Width declaration and forwarding interface | 1 |
| Component output length; deskew; clamp window | 3 |
| SD Delta; VGA Delta | 2 |
| RGB/YBR floor and fraction; RGB/YBR nearest; bandlimit sampling | 3 |
| Generated-profile fit; component fit | 2 |
| Integer/modular phase; fractional phase; Famicom carrier; Famicom phase | 4 |
| RF storage/allocation; Sys-YC width/storage | 2 |
| Total | **19** |

When an entry is resolved, update its evidence and status in the map, then
update this breakdown and the report metric. Do not count a provisional
status as numerical acceptance or hide its deferred/not-certified blockers.

## Unresolved representatives and blockers

Each empirical rejection applies only to its named control and tested domain.
Other listed methods are **deferred** unless marked **not certified**; both
statuses block Stage 4 completion. These groups identify the current work,
not an exhaustive catalog of every mathematically conceivable alternative.

| Operation group | Re-audited disposition and remaining work |
|---|---|
| Exact clock, carrier and ratio lookups | The single-component exact-output methods above are analytically excluded on their witnesses. The tagged integer candidate matches sampled GPU lookup values, but full replacement and consumer integration are **not certified**; other selected lower-priority representatives are **deferred**. |
| Working/output width, uniform length and profile storage length | The cited direct-FP32 controls are **rejected empirically** on their respective documented cases. Bounded limb candidates match sampled cases but wider domains and their general fallback are **not certified**; applicable priority 1-5 representatives are **deferred**. See [width and profile API](PSEUDO64_STAGE4_API.md). |
| Non-pixel raster | The direct-FP32 working-rate control is **rejected empirically** on the [documented SD cases](PSEUDO64_STAGE4_RASTER.md#non-pixel-working-rate-raster-controls). The bounded candidate and general fallback are **not certified** for all required domains; other applicable lower-priority representatives are **deferred**. |
| Field rate | Direct FP32 and the specific multiply-before-divide rearrangement are **rejected empirically** on the [documented field-rate cases](PSEUDO64_STAGE4_FIELD_PHASE.md#field-rate-and-famicom-carrier-probes). The bounded candidate and general fallback are **not certified** for the complete domain; other representatives are **deferred**. |
| Display Delta and presentation fit | Direct-FP32 and the specific tested VGA algebraic controls are **rejected empirically** on their [Delta](PSEUDO64_STAGE4_WIDTH_CONSUMERS.md#display-width-and-filter-ratio-priority-controls) and [fit](PSEUDO64_STAGE4_PRESENTATION_COMPILATION.md#vga-fitting-priority-controls) domains. Sampled constants and bounded fit candidates are **not certified** as general methods; other representatives are **deferred**. |
| Deskew, clamp, sampling and output length | The tested [sampling control](PSEUDO64_STAGE4_SAMPLING.md#sampling-and-precomputation-experiment) is **rejected empirically** only for its observed differences. Bounded methods and full caller behavior are **not certified**; representative alternatives and untested domains are **deferred**. The synthetic clamp counterexample does not by itself reject a method over all real caller inputs. |
| Phase, Famicom carrier and gate-sensitive consumers | Sampled candidates do not certify the full phase, receiver and discrete-gate domains. Required contraction semantics and candidate behavior are **not certified**; lower-priority representatives are **deferred**. Preserve the [documented counterexamples](PSEUDO64_STAGE4_FIELD_PHASE.md#field-rate-and-famicom-carrier-probes) for the particular tested controls only. |
| Packing, unpacking and forwarding | Sampled canonical transport and interface evidence does not certify every required domain or consumer. Those obligations are **not certified**; alternative representations and applicable priority representatives are **deferred**. Forwarding-only callers inherit the producer and consumer dispositions rather than acquiring artificial arithmetic priorities. |

Define the remaining representative methods and domains before assigning
individual dispositions. Do not treat a family-wide label in this summary as
a proof that every member fails or is inapplicable. The priority-7 general
software fallback is a specified design, **not certified** or implemented.
