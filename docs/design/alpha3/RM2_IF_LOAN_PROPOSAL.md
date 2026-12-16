# RM2 proposal: immutable local loans across one `if` join

**State:** The bounded design was approved for implementation. PR #145 merged
the Python checker/interpreter/C path, HIR/MIR v3 and native v6 readers, and a
conservative native source proof. PR #146 merged the native v6 producer at
`8e0c118` before qualification was complete. Local Windows and WSL qualification
and the clean hosted Ubuntu/Windows full workflow have since passed on that
unchanged code tree. The bounded RM2 implementation is qualified.
The [RM1 contract](LOCAL_BORROW_CONTRACT.md) remains authoritative outside
this bounded `if` shape.

## Implementation checkpoint (2026-12-09)

- I01 passes through the public Merit-native v6 project interface for both
  true and false conditions. The generated C executes and matches the Python
  interpreter. The existing grammar requires `if (x)` for the local `i32`
  condition in this probe; `if x {` is parsed ambiguously as a struct literal.
- I02 passes with reads in both arms and one observable owner destructor.
- I03 passes with a proven non-retaining borrowed-parameter call in one arm
  and an ordinary helper function in the same v6 module.
- A focused RM1 compatibility probe found and corrected module-wide v6
  selection when an unrelated helper had an `if`. Preflight now selects v6
  only when the local borrow and `if` belong to the same function; the
  straight-line RM1 function remains v5.
- I04-I08 reject before artifact publication. The focused test compares native
  and Python M5402/M5403 identities, primary spans, and note spans where
  those stable identities apply. I07's unknown call remains an M3004 oracle
  rejection and a native fail-closed 907; no M54xx identity is asserted for it.
  Two additional owner-write variants inside either arm also reject as M5402,
  preserving the conservative common-end rule.
- `tests/project/test_rm2_native_v6_artifact.py` passes twelve focused cases;
  `tests/project/test_rm1_native_v5_artifact.py` passes two compatibility cases;
  `tests/project/test_bootstrap_local_loan_origin.py` passes its native proof
  regression. `tests/project/test_rm2_fresh_stage_parity.py` passes on the
  corrected final producer (4m35s,
  Windows): fresh isolated stages 0/1/2 agree on all accepted/rejected native
  observations, and each stage builds and runs I01-I03 through the public
  command with identical MIR/C/header bytes. Its external log is
  `D:\Temp\merit-tests\rm2-fresh-stage.log`. The canonical fast gate passes
  (107 tests), and the canonical short PR gate passes (141 tests plus the
  212-test reference corpus and 23 same-source convergence tests, 2m27s);
  focused Python execution, source-artifact, and compatibility
  tests pass (51 tests); the RM2 checker/HIR/MIR contract tests pass (24 tests).
  At this checkpoint, subsystem, self-hosting, full Windows, and Linux gates
  remained unverified on the continuation branch. The existing native v4
  public artifact entry test also passed (one test).
- An isolated comparison built the merged PR #145 compiler and the continuation
  compiler from their respective source trees. The same Alpha.2 v4 request
  produced byte-identical transport (SHA-256
  `7c8abf2c5f3dc0b5c456f1a8c07861991f8c021c2cc68f73e473eef0b5c90aba`);
  a straight-line RM1 v5 request was also byte-identical (SHA-256
  `c0a8baa7ee37a2ee757b6e58b478f4b4336ca753fda8e27e70ef93807f428879`).
  The external log is `D:\Temp\merit-tests\rm2-legacy-byte-compare.log`.

## Post-merge qualification (2026-12-16)

All local results below used the unchanged RM2 code at merge commit `8e0c118`.
The logs are outside the repository under `D:\Temp\merit-tests`.

| Gate | Platform and command | Result | External log |
| --- | --- | --- | --- |
| Subsystem | Windows, `.venv\Scripts\python.exe scripts\gate.py subsystem --durations 50` | 1,004 passed; 2h35m50s | `rm2-subsystem-main-8e0c118.log` |
| Self-hosting | Windows, `.venv\Scripts\python.exe scripts\gate.py self-hosting` | Fresh stages and 10/10 acceptance projects passed; 13m33s | `rm2-self-hosting-main-8e0c118.log` |
| Full | Windows, `.venv\Scripts\python.exe scripts\gate.py full --durations 50` | 1,922 pytest tests, 11 M7 tests, and 10/10 acceptance projects passed; 3h41m11s | `rm2-full-main-8e0c118-corrected-env.log` |
| Fast | WSL Ubuntu, `PYTEST_ADDOPTS=--capture=sys .venv-wsl/bin/python scripts/gate.py fast` | 107 passed; 11.87s | `rm2-linux-fast-main-8e0c118-syscapture.log` |
| Full | WSL Ubuntu, `PYTEST_ADDOPTS=--capture=sys .venv-wsl/bin/python scripts/gate.py full --durations 50` | 1,921 passed, 1 skipped; 11 M7 tests and 10/10 acceptance projects passed; 6h49m12s | `rm2-linux-full-main-8e0c118.log` |

The Windows full gate's first launch omitted `.venv\Scripts` from `PATH`, so
the modernization defect-matrix test could not find the installed `merit.exe`.
That single test passed with the corrected environment before the full rerun.
The WSL fast gate initially stopped before collection because pytest's default
file-descriptor capture failed on the mounted D-drive temporary directory.
`PYTEST_ADDOPTS=--capture=sys` allowed the fast and full gates to execute with
the same test selection and all temporary files on D. These were launch and
filesystem issues, not RM2 semantic failures. The WSL full run used Python
3.14.4; Windows used Python 3.13.15.

The deliberate [hosted full workflow](https://github.com/JENkt4k/merit/actions/runs/49823138260)
completed successfully against merged `main` with Python 3.11. Ubuntu full
pytest, four bootstrap-bundle shards, four project shards, destructor artifacts,
full acceptance, and the aggregate Ubuntu full gate passed. Windows full
pytest, full acceptance, and the aggregate native Windows full gate passed.
The documentation changes in the qualification PR do not alter compiler code,
tests, or gate selection; the hosted run validates its unchanged source tree.

## Bounded semantic-coherence check

| Boundary | Finding on this implementation |
| --- | --- |
| Origin and loan identity | One proven pre-branch local reference retains its source binding and owner identity in v3 effects. Strict decode checks create/use/end ordering and the common join. No issue in the tested shape. |
| Access and owner authority | Reads in either arm do not transfer destruction authority. Owner writes or drops in either live arm reject as M5402, including after an arm's local final use. No issue in the tested shape. |
| Cleanup | I02's two arms converge before one explicit owner drop and one destructor trace. Reference bindings have no independent destructor. No issue in the tested shape. |
| Framing and compatibility | New semantics require HIR/MIR v3 and bundle v6; v2/v5 readers reject join effects. An unrelated helper `if` originally selected v6 for an RM1 straight-line loan; the function-span preflight repair restores v5 and is covered by a regression. Representative v4/v5 bytes match the merged baseline. |
| Diagnostic/unsupported flow | I04-I08 fail before artifact publication. M5402/M5403 spans and creation notes match the Python oracle where defined. Unknown calls and loops remain fail closed. General control-flow loans remain deferred. |

No confirmed soundness blocker or Alpha.2 compatibility defect remains in the
focused matrix or final qualification. RM2's bounded implementation is ready
for manual merge review of the evidence closure.

The remainder of this document records the original design proposal and its
representation rationale. References below to "proposed" or "later" describe
the pre-implementation review, not the current producer status.

## Why this slice

RM1 proves a fixed final use in straight-line code and capability blocks. The
reference checker rejects a function with a local loan and any `if`, `while`,
`match`, or `try_let` (`Checker.prove_local_loans` in `merit/compiler.py`). The
native source proof also returns its unsupported status on an `if` statement
(`derive_source_local_loan_uses` in `mir_source_function_records.mrt`). A single
acyclic `if` join is the next useful proof boundary. It can establish branch
read permission and a common post-branch owner action without choosing loop
fixed points, merged origins, mutable references, or new syntax.

The proposed **minimum** keeps one immutable loan of a known owner created
before the `if`. Either arm may read it or pass it to a proven non-retaining
`borrow T` parameter. Both arms fall through to one join. The owner remains
valid and unchanged until that join. The loan ends at the join before an owner
write, move, replacement, or drop. An arm with no reference use still traverses
the same join. No branch creates or reassigns the reference or origin. The
program has no loop, `match`, `try`, escaping reference, return from an arm, or
unknown/retaining effect in this proposed minimum.

This is a conservative common-end proof: it does not promise owner mutation
inside an arm after that arm's last use. Such path-specific early ends are a
separate acceptance decision. The reference itself has no cleanup; the owner
retains exactly-once destruction authority on every path.

## Proposed executable matrix

These are candidate programs for a later implementation PR. They are **not**
claims about current compiler acceptance. Each complete test would include a
`module`, function, and required declarations using existing Merit syntax.

| ID | Shape | Proposed outcome and reason |
| --- | --- | --- |
| I01 | `var x:i32=1; let r: borrow i32=borrow x; if x { print(r); } x=2; print(x);` | Accept: read on true edge, common end, then owner write. Output `1,2` when condition is true. |
| I02 | An owned `Box` origin with `if c { print(r.value); } else { print(r.value); } drop(x);` | Accept: both edges read, common end, one owner destruction and one custom-destructor trace. |
| I03 | `if x { inspect(r); } else { print(0); } x=2;` | Accept only when `inspect(borrow p:T)` is proven non-retaining; one edge has no use. |
| I04 | `if x { x=2; } print(r);` | Reject: one reachable edge writes the origin before a later use. Preserve a conflict diagnostic with creation note. |
| I05 | `if x { drop(x); } print(r);` | Reject: one reachable edge invalidates the origin before a later use. |
| I06 | `if x { return r; } print(r);` | Reject reference escape; early-return joins are outside the minimum even when the return value is changed. |
| I07 | `if x { unknown(r); } print(r);` | Reject unless the call has a proven compatible non-retaining effect. |
| I08 | `if x { print(r); } while x { print(r); }` | Fail closed: loop loan proof is outside this slice. |

The later tests must vary true/false conditions, owner types with observable
destructors, both arm orders, and nested calls with proven effects. The accepted
shapes must compare Python interpreter, Python C, Merit-native project C, and
fresh stage-1/stage-2 output and cleanup. Rejected shapes must fail before
project artifact publication with matching stable diagnostics and spans.

## Compiler and representation audit

| Boundary | Required work before acceptance |
| --- | --- |
| Parser and binding IDs | Reuse existing `if` and contextual local-borrow syntax. Preserve origin/reference binding IDs and branch source spans; no new syntax. |
| Python checker | Replace the blanket `if` rejection only for the bounded shape. Compute reachable uses and conflicting owner effects on both arms; prove owner validity at the join. Unsupported flow still fails closed. |
| Python HIR/MIR and interpreter/C | Emit a branch and common loan end with deterministic instruction identity; execute the condition once; compare true/false traces and owner cleanup. |
| Merit-native proof and backend | Extend source/CFG proof and writer together. The current source-use proof rejects `if`; its linear last-use statement index is insufficient by itself to prove a branch join. Never narrow diagnostic 907 until complete v5 C/header/MIR production and validation succeeds. |
| Serialization | Use the conditional HIR v3/MIR v3/native v6 transition proposed below for this control-flow feature. Preserve byte-identical RM1 and Alpha.2 artifacts and require old readers to reject new versions. |
| Public interface and stages | Publish complete artifacts only after proof. Compare canonical bytes, diagnostics, outputs, and cleanup from independently built stages with no Python semantic fallback. |

## Evidence gate for a later implementation

1. Review the exact accepted/rejected matrix and source spans. Decide whether
   the common-end restriction is sufficient for this slice.
2. Review the proposed version transition and exact join-end encoding before
   writing production artifacts. Reject missing, duplicate, misplaced, or
   path-incomplete loan ends.
3. Add focused checker, execution, HIR/MIR, native-v5, malformed-artifact, and
   legacy-byte regressions. Test both branch outcomes and destructor paths.
4. Build fresh isolated stage-1/stage-2 compilers through the public project
   interface and compare independent acceptance, rejection, artifacts, and
   traces. Qualify final code with subsystem, self-hosting, and hosted Windows/
   Ubuntu full gates under the repository gate policy.

## Decisions requiring review

- Approve I01-I03 as the minimum, or prefer the smaller branch-local-only loan
  with no loan live across a join. The latter proves less user-visible behavior.
- Decide whether owner operations inside an arm after that arm's final use are
  deliberately deferred. The proposal defers them.
- Confirm the common join is the loan end even when an arm has no use, and
  approve the versioned representation below before coding.

## Representation review finding

The present MIR v2 reader explicitly rejects any loan-bearing function unless
it has **one block with a return terminator** (`_validate_local_loan_effects`
in `merit/bootstrap/mir_contract.py`). It then checks one global, linear
instruction interval between create and end, and walks only that block for
owned-local liveness. The native MIR v2 writer anchors `end` to the last use's
instruction ID (`canonical_mir_append_one_reference_loan_effects` in
`mir_resolved_source_function_bundle.mrt`). On a branch, that instruction may
not run, and an arm without a use has no end anchor. Reusing those v2 rules
would admit an unproved path or incorrectly reject a sound join.

HIR v2 already has an `if` node kind and local-loan bindings, but its reader
validates identity, shape, and postorder, **not** per-edge loan liveness. An old
HIR v2 reader could therefore accept a branch-bearing loan as if it had RM1's
straight-line proof. Native v5 publication requires canonical MIR v2 and its
strict reader. These are evidenced boundaries, not optional extension slots.

**Recommendation for review:** conditionally emit HIR v3, MIR v3, and native
bundle/protocol v6 only for the approved loan-bearing `if` shape. Keep HIR
v1/v2, MIR v1/v2, and native v4/v5 bytes and readers unchanged for existing
programs. A new v3/v6 reader must reject unknown fields, mixed versions,
incomplete framing, and loan effects with no proof of a common join. The old
readers must reject the new outer versions before interpreting payloads.

The proposed MIR v3 loan `end` effect anchors to **entry of the join block**,
with a block ID and an explicit entry phase, rather than to the last use in
either arm. Its validator must prove that the join postdominates the create
and both arm exits, that all recorded uses are reachable before that entry,
that no owner invalidation conflicts on either path, and that owner cleanup
remains once per reachable exit. A deterministic ordering rule must distinguish
block-entry effects from instruction effects. The exact serialized field names
and numeric discriminants remain for implementation review; no v3/v6 producer
is authorized by this proposal alone.

No decision here changes RM1, R4-R8, `ByteSlice` backing-owner policy, or the
provisional concurrency directions.
