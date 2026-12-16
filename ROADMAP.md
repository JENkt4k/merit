# Merit Roadmap

## `v0.1.0-alpha.1` release gate

The first alpha closed a deterministic, resource-safe component-language subset. Its ordered gates are complete: portable left-to-right expression lowering, unique semantic binding IDs, the ephemeral returned-borrow boundary, release-document consolidation, the multi-module exact-decimal ledger acceptance application, arbitrary-precision numeric reference coverage, and the final local/specification audit.

The alpha does not require stored references, lifetime parameters, async, concurrency, networking, LLVM, trait objects, specialization, tensors, or package-registry work.

## Proven foundation

- Epoch I established exact numerics, bounded values, contracts, capabilities, stable layouts, interpretation, native C generation, and differential testing.
- Epoch II established projects/modules, visibility, enums, typed propagation, strings, owned buffers, explicit allocation, filesystem reads, and CFG-shaped MIR.
- Epoch III established explicit generics and coherent traits, generic collections, typed filesystem errors, allocator identity, destructors, stable shared libraries, structured diagnostics, qualified imports, object caching, ordered expression lowering, binding IDs, and validated ephemeral borrowed returns.

## After the first alpha

### `v0.1.0-alpha.2` trusted replacement compiler

Alpha.2 eliminates Python semantic authority from normal production
compilation while retaining the Python compiler as an independent oracle. The
replacement compiler qualified as trusted for the documented Alpha.1 surface.
M1-M10 are complete and the release is tagged.

Early bootstrap work established deterministic native lexer/parser records and canonical expression AST/HIR/MIR contracts. Development has since moved vertically through real source-backed functions and projects rather than waiting for every isolated stage fixture to reach whole-language coverage first.

### Completed replacement boundaries

1. Merit-native lexer and source-oriented statement/clause/expression discovery for the measured bootstrap corpus.
2. Canonical expression AST/HIR/MIR contracts with differential Python-oracle and interpreter/native evidence for their measured cases.
3. Source-backed function records carrying body instructions and source provenance.
4. Function contracts and contract-local metadata in the native path.
5. Whole-function assembly records and deterministic instruction-source identity.
6. Ownership bindings/effects and path-sensitive control-flow integration.
7. CFG records and deterministic placement integrated with resolved source functions.
8. Capability identities/effects carried through the resolved source-function boundary.
9. Versioned resolved-source-function snapshots and multi-function bundle framing.
10. Canonical replacement MIR reconstruction and deterministic C/native execution from native-resolved artifacts.
11. Production project replacement mode that consumes prepared native artifacts and refuses Python fallback.
12. Source-digest validation and atomic preparation/publication of replacement artifacts.
13. A first-class `NativeReplacementDriver` executable boundary with a concrete Merit-native replacement driver.
14. Complete documented Alpha.1 statement/control-flow, resource/lifecycle, exact-numeric/aggregate, generic/trait, and module/project/export surfaces through replacement compilation (M1-M5).
15. Canonical accepted/rejected Alpha.1 same-source corpus convergence between the independent reference compiler and production replacement compiler, including deterministic replacement-artifact evidence (M6).

### Immediate critical path

`ALPHA2_CLOSURE.md` is the historical detailed evidence ledger. **M1-M10 are
closed.**

M7 acceptance-project migration closed in PR #113. M8 production-path cutover
closed in PR #114. M9 stage reproducibility/trust closed in PR #115 under the
canonical comparison contract in `docs/M9_REPRODUCIBILITY.md`.

M10 closed the release audit, and `v0.1.0-alpha.2` is tagged at `53699f2`.

### Post-Alpha.2 direction

`POST_ALPHA2_CLEANUP.md` is closed through its final campaign audit in PR #126.
Its semantic numeric-identifier migrations and separately tracked bootstrap/
test-infrastructure defects completed without renumbering or changing language
semantics.

**Self-hosting** closed through SH6 in PR #135: the trusted replacement reproducibly compiles
its complete 46-module source through the normal public project interface,
with a versioned stage-equivalence report and the Python oracle kept independent.
Hosted Ubuntu and native-Windows full and self-hosting gates passed. `SELF_HOSTING.md`
records final-tree qualification evidence and the campaign closure.
Separate compilation and dependency-granular caching remain a natural
infrastructure boundary. Alpha.3 RM1 implemented immutable function-local
stored borrows in PR #142 under the reviewed RM0 contract. General stored
references/lifetimes and scientific arrays remain later semantic/domain work
rather than implicit Alpha.2 or RM1 scope.

The separate Alpha.3 RM0 design milestone closed in PR #140 and is tracked in
`ALPHA3_RESOURCE_MODEL.md`. Its approved first slice closed as RM1 in PR #142;
`RM1_IMPLEMENTATION.md` records the implementation and qualification evidence.
The next bounded slice, RM2's immutable local loan across a single `if` join,
is implemented and qualified in PRs #145 and #146; its precise scope and gate
evidence are in `docs/design/alpha3/RM2_IF_LOAN_PROPOSAL.md`. Broader
control-flow loans remain a separate future decision.
`docs/design/MEMORY_RESOURCE_MODEL.md` remains a proposal for deferred work,
not authorization for the next feature.

### Documentation path

The user-facing programming manual lives under `docs/manual/` and should advance one stable semantic checkpoint behind implementation. Manual examples should be executable repository examples or otherwise gated so documentation drift becomes a test failure rather than silent prose decay.

### Trust criteria

Trust is based on deterministic typed contracts, accepted/rejected corpus parity, interpreter/native agreement, stable artifact framing, compile-pass/fail coverage, real acceptance behavior, and reproducible stages. M6-M9 satisfy those compiler trust boundaries; M10 closes release documentation and audit.

Persistent hosted CI is a verification aid for the local/reproducibility gates; it does not replace bootstrap trust criteria.

Async, concurrency, networking, LLVM, richer trait machinery, scientific arrays/tensors, registry/package infrastructure, formatter/LSP work, and broad platform automation remain post-alpha roadmap topics. They must not displace semantic correctness or replacement of the normal compiler path.
