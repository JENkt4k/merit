# RM3 proposal: path-specific final use in one `if`

**State:** Design candidate only. RM2 closed through PR #147. This document
does not authorize compiler changes or broaden the approved local-reference
relationship. The RM1 [local-borrow contract](LOCAL_BORROW_CONTRACT.md) and RM2
[join ledger](RM2_IF_LOAN_PROPOSAL.md) remain authoritative for executable code.

## Decision and why this boundary

RM2 proves one immutable reference created before an acyclic `if` and ends its
loan at the common join. It deliberately rejects an owner write inside either
arm, even after that arm's final reference use. The F model separates origin
validity, read permission, and owner write/destruction authority; A-style
inferred final use permits the write once that *path* can no longer use the
reference. RM3 can test that existing semantic direction without adding a new
resource relationship or syntax.

| Candidate | Capability | Cost and risk | Reversibility and recommendation |
| --- | --- | --- | --- |
| A: direct scalar owner assignment after per-arm final use | Accept a useful false rejection while the owner stays valid at the join. | Requires per-edge proof and a versioned path-end effect; no path-dependent cleanup state. | Design is reversible before implementation. Once published, v4/v7 bytes remain a compatibility contract. **First RM3 slice.** |
| B: move, drop, or replacement inside an arm | Allows more owner operations after final use. | May leave different owner validity, allocator provenance, and cleanup obligations at the join. | Hard to retract accepted cleanup behavior. Defer to a separate contract and evidence matrix. |
| C: nested branches, `match`, loops, or early exits | Generalizes the control-flow proof. | Needs more CFG paths, postdominance and possibly fixed-point reasoning. | Hard to narrow once accepted. Defer. |

The candidate keeps RM2's one known-origin immutable local reference, one
`if (condition)` with explicit then/else arms, both arms falling through to a
join, and one mutable **copyable scalar** origin binding. The condition keeps
RM2's proven simple shape and is evaluated once. Direct `x = expression` is
permitted in an arm only after the reference's final read or proven
non-retaining borrowed call on that same path. The right-hand side must be an
already valid, effect-proven pure copyable scalar expression: it cannot use the
local reference, mutate the origin, or hide an unknown call. It is evaluated
once. The owner remains valid at the join. A reference may remain
lexically in scope, but no use may follow its path-specific end. Both arms are
analyzed even when the condition is a constant.

If an arm does not use the reference, its loan ends at that arm's entry. If an
arm uses it, its loan ends immediately after that arm's last proven use.
Neither arm may create/rebind the reference or origin, return early, perform
an owner move/drop/replacement, call with unknown or retaining effects, or
introduce another control-flow construct. A branch with no owner assignment
keeps RM2's existing representation and behavior. Direct scalar assignment
after the join remains RM2 behavior. Projected writes, owned-field writes, and
multiple local references remain outside this first RM3 slice.

## Executable acceptance and rejection matrix for review

All snippets extend `var c:i32=1; var x:i32=1;
let r: borrow i32=borrow x;` inside `fn main()->i32` and use existing syntax.
Each accepted shape must run with `c=0` and `c=1`; a newline-separated print
trace is part of the oracle. A complete test supplies a module and return.

| ID | Body after reference creation | Candidate result |
| --- | --- | --- |
| P01 | `if (c) { print(r); x=2; } else { print(r); } print(x);` | Accept. True prints `1,2`; false prints `1,1`. End follows the true-arm read and the false-arm read respectively. |
| P02 | `if (c) { x=2; } else { print(r); } print(x);` | Accept. True arm ends the unused loan at entry; the other arm ends it after the read. This must not be rejected because the other arm's use is later in source order. |
| P03 | `if (c) { print(r); x=2; } else { print(r); x=3; } print(x);` | Accept. Each path has one end before its owner assignment; the owner is valid at the join. |
| P04 | `if (c) { inspect(r); x=2; } else { print(r); } print(x);` | Accept only if `inspect(borrow p:i32)` has a proven compatible non-retaining effect. The call is a reference use. |
| N01 | `if (c) { x=2; print(r); } else { print(r); }` | Reject `M5402` at the conflicting write, with a creation note: a later use is reachable on that path. |
| N02 | `if (c) { x=2; } else { print(r); } print(r);` | Reject the write before a reachable post-join use. RM3 does not end a path's loan while a later use remains possible. |
| N03 | `if (c) { print(r); unknown(r); x=2; } else { print(r); }` | Reject before publication. An unknown or retaining call cannot be treated as a proven final use. |
| N04 | `if (c) { print(r); drop(x); } else { print(r); }` | Fail closed: owner validity and cleanup differ at the join. Move and replacement variants remain deferred too. |
| N05 | `if (c) { print(r); x=2; print(r); } else { print(r); }` | Reject `M5402`: the first read does not prove final use. |
| N06 | Nested `if`, `while`, `match`, early return, reference escape, or reference rebinding | Preserve the current fail-closed behavior and existing diagnostics where already defined. |

P02 and N01 together distinguish per-path proof from a source-order index.
N02 prevents a premature end that would admit a dangling or stale read. N04
keeps exactly-once cleanup within the already proven RM2 join state. A later
review may widen the positive matrix to copyable fields or owned aggregates;
that is not implied by this proposal.

## Current executable baseline and affected boundaries

On merged `main` at `6d9eee1`, the focused Python checker/HIR/MIR suite passed
**24 tests** with
`.venv\Scripts\python.exe -m pytest -q tests\test_alpha3_if_loan_checker.py tests\test_alpha3_if_loan_hir.py tests\test_alpha3_if_loan_mir_contract.py`.
Small checker probes for P01, P02, and N01 all currently reject
with `M5402`. Existing native v6 tests also require rejection of a write after
an arm's last use and a write in the other arm. These are deliberate RM2
limits, not regressions.

| Boundary | Concrete RM2 limit and RM3 proof obligation |
| --- | --- |
| Python checker | `Checker.prove_local_loans` extends one `last_use` to the last arm statement. `check_local_owner_effect` compares each effect with that global index. Replace this only for the approved one-`if` shape with per-edge last-use and conflict proof. Preserve binding IDs, spans, and old diagnostics. |
| HIR and source lowering | HIR v3 validates one `if` shape and loan identity but has no per-arm end proof. The source HIR builder selects v3 for any supported loan-bearing `if`. A new semantic path-end record must be explicit and strictly checked. |
| MIR and interpreter/C | MIR v3 requires exactly one end at join entry and rejects every owner write before it. New output must represent one end per reachable arm, prove end-before-write and no later use, then meet one valid owner at the join. Interpreter and generated C must evaluate the condition and assignment once and agree on outputs. |
| Merit-native producer | `sfr_local_loan_if_join` advances one linear end to the last arm; `check_source_local_loan_explicit_owner_effects_detailed` sees the write as live. Source proof, MIR writer, C/header publication, and diagnostic mapping must advance together. Do not narrow status 907 until the complete native artifact validates and executes. |
| Public project/stages | Independently produced project bundles must pass strict prepare/load/build, compile and run, and agree across fresh stage 0/1/2 compilers without Python semantic fallback. |

## Representation recommendation for review

The existing framing has **no evidenced must-understand extension slot** for
this change. HIR v3 lacks a path-end field and may accept the structural nodes
without proving their lifetime meaning. MIR v3's reader requires one
join-anchored end and rejects writes before the join. Native v6 transport
requires canonical MIR v3. Reusing those versions or relaxing their readers
would change the RM2 compatibility contract. Recommend conditional **HIR v4,
MIR v4, and native bundle/protocol v7** only for programs exercising P01–P04;
retain byte-identical v1/v2/v3 HIR/MIR and v4/v5/v6 project artifacts for
programs without this new shape. Old readers must reject new artifacts at the
outer version before interpreting loan effects. New readers must still accept
and strictly validate old versions.

The proposed new record carries the reference and origin binding IDs, the
selected arm block ID, a deterministic boundary (`arm_entry` or
`after_instruction`), an instruction ID when applicable, and a non-empty
source span. `after_instruction` is anchored to the final use; `arm_entry`
uses that arm's opening-brace span. Serialize then-arm effects before else-arm
effects, and source instruction order within each arm. A validator must reject
missing/duplicate path ends, an end in the wrong arm, a use or conflicting
write on a path before its end, a use after its end, unknown IDs or phase,
mixed versions, malformed lengths, and a path whose owner is invalid at the
join. No numeric tag is chosen here; implementation must define named
identifiers at canonical encoding boundaries.

## Implementation and qualification sequence after approval

1. Freeze the P/N matrix, diagnostic policy for deferred N04, path-end record,
   and exact version pairing in a reviewed design PR.
2. Implement the Python checker, source-to-HIR/MIR lowering and strict
   malformed-artifact tests together. Compare accepted and rejected cases with
   the existing RM2 suite; preserve old canonical byte digests.
3. Verify interpreter/C output and single evaluation on both branch outcomes.
   Assert no new destructor or allocator effect for the scalar owner and rerun
   RM2's owned-origin cleanup regression.
4. Implement the Merit-native source proof and complete v7 MIR/C/header bundle
   through the public project interface. Match diagnostics and spans; fail
   before publication for every N case.
5. Build fresh isolated stages and compare acceptance, rejection, canonical
   bytes, output, and cleanup. Use focused tests first, then the canonical
   subsystem, self-hosting, and full Windows/Linux gates at meaningful
   qualification boundaries.

## Human decisions before compiler implementation

1. Approve candidate A and P01–P04 as RM3's first bounded control-flow acceptance,
   with direct copyable-scalar owner assignment only; or choose a smaller
   matrix. B and C remain separate future work.
2. Approve the conditional v4/v4/v7 version transition and two arm-local end
   boundaries, subject to exact record layout review. A v3/v6 reuse would need
   a concrete old-reader safety and byte-compatibility argument absent today.
3. For safe-looking but deferred move/drop/replacement after final use (N04),
   retain RM2's existing rejection identity until its own contract, or use an
   explicit unsupported-flow diagnostic. Neither choice permits publication.

No decision here authorizes mutable references, general lifetimes, regions,
Shared/Weak, tensors, concurrency, or the separate `Vec<Sample>` compiler gap.
