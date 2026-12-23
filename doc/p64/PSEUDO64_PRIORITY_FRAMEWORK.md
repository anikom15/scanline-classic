# Pseudo-FP64: Priority Framework

Part of the [evaluation plan](PSEUDO64_EVALUATION_PLAN.md).

## FP64 mitigation priority

Prefer lower numerical priority values when their behavior meets the
documented operation contract. A proposed priority is the lowest demonstrated
viable choice among the methods evaluated, not necessarily a proven minimum.

| Priority | Technique | Preferred use |
| --- | --- | --- |
| 0 | Direct FP32 demotion | Where rounding and precision loss are demonstrably harmless |
| 1 | Algebraic simplification | Eliminate FP64 operations while preserving required intermediate rounding |
| 2 | Range reduction and normalization | Phase, periodic quantities and bounded offsets |
| 3 | Split representation / precomputation | High-low components, exact profile constants and shared values |
| 4 | Compensated FP32 arithmetic | Two-float or three-float expansions for continuous results |
| 5 | Bounded integer arithmetic | Exact counters, ratios, products, comparisons and modular operations |
| 6 | Bounded integer-limb emulation | Exact binary64 rounding, division and discrete boundaries |
| 7 | General software FP64 | Last resort when specialized bounded methods cannot cover the operation |

The priority describes mitigation risk and target complexity, not a mandate to
rewrite production code. Direct demotion is not acceptable when it changes
discrete indices, gate decisions, exact width transport or rounding-sensitive
boundaries. Bounded integer limbs are a fallback where simpler methods have
not been shown sufficient, not a requirement for every operation.

### Bounded priority investigation

The following finite families bound representative priority investigation.
For each operation, define the finite set of representative concrete methods,
selecting at least one per applicable family, and record each method's domain
and disposition. Identify a structural reason when a family is inapplicable.
Testing one method does not rule out other methods in that family or tier;
optional further optimization is separate work.

| Priority | Representative families |
| --- | --- |
| 0 | Direct FP32 demotion preserving the original operation order |
| 1 | Exact cancellation; power-of-two scaling or another applicable identity |
| 2 | Periodic reduction; bounded normalization or offset reduction |
| 3 | Precomputed constants; split high/low representation |
| 4 | Error-compensated sum; error-compensated product or quotient |
| 5 | Bounded integer or fixed-point arithmetic; bounded modular arithmetic |
| 6 | Fixed-size integer-limb arithmetic with explicit binary64 rounding |
| 7 | General software binary64 arithmetic |

Prefer inexpensive analytical screening before additional prototypes.
Classify each selected method or explicitly bounded family as:

- **Rejected empirically:** identify the tested method, applicable domain and
  reproducible counterexample.
- **Excluded analytically:** give the assumptions, domain and mathematical
  argument, such as information loss or an insufficient precision bound.
- **Inapplicable:** explain why the specific defining mechanism cannot address
  the operation; do not extend that conclusion to unrelated methods.
- **Not certified:** evaluation has not established that the method satisfies
  its contract, but neither a rejection nor an exclusion has been established.
- **Deferred:** the selected investigation has not yet been carried out.

Also record a viable candidate and its evidence and domain separately from
these dispositions. Failure to establish correctness is not proof of
infeasibility. One counterexample or analytical argument rejects only the
identified method or bounded family, not automatically its entire priority
tier. An entry proposing priority 1 needs a disposition for its selected
priority-0 method, not priorities 2 and above. Record plausible alternatives
outside the selected finite set as residual uncertainty; do not require
exhaustive exploration of conceivable algorithms.

A provisional priority can be recorded when lower-priority representatives
are deferred or not certified. Track the two statuses separately, including
unresolved candidates and domains, as post-migration follow-up rather than
Stage 4 finalization blockers. Deferral does not establish viability, numerical
acceptance or a proven minimum. Do not describe an untested proposal as
demonstrated.

### Contract and representation

For each method distinguish:

- **Semantics:** required values, intermediate rounding, comparisons, valid
  fallback behavior, and supported domain.
- **Transport:** information that must survive storage, stage boundaries and
  forwarding to each consumer.
- **Computation:** the representation and precision required by that consumer.

Use the representation each contract requires: binary32, canonical components,
bounded integers, binary64 bits or another defined representation. Exact
binary64 bits are a fallback, not a universal interface requirement.
Different methods may use different internals behind stable contract
interfaces. A shared method may dispatch to domain-specific implementations
when their conditions and behavior are documented, each preserves the full
applicable contract, and an identified general fallback covers other supported
inputs. Do not expand a supported domain merely to make an algorithm universal
or substitute preset-specific shortcuts for a shared contract.

