# Targeted architecture follow-up - Revision 3

**Verdict: CHANGES REQUIRED** - one blocker for task 1.2.

Reviewed only F1-F3 and the WAL observation in the [previous follow-up](review-astra-architecture-followup.md) against the [Revision 3 response](architecture-review-response.md#review-status). References below use [O](specs/workflow-orchestration/spec.md) for orchestration, [P](specs/workflow-planning/spec.md) for planning, [D](design.md) for design and [T](tasks.md) for tasks.

| Question | Status | Contract and acceptance evidence |
| --- | --- | --- |
| AR-01 | RESOLVED | O79-104, 317-322, P7, D17-21, T1.1/5.3. Each reserved marker excludes generic classification even when skipped. Reject generic Release without prerequisites on create and reload before persistence or dispatch. Independently reject dispatch and recovered success with a plausible candidate but no trusted current Quality Gate. |
| AR-04 | RESOLVED | O218-233, D51-63, T3.2. Completion records an outcome. Attributable finality can clear a hold. Authorization and claim separately require safe repetition. A completed external Release followed by local failure cannot repeat. An unrestored partial import also fails. A proven transient pre-start failure remains eligible. |
| AR-07 | RESOLVED | P39-41, O293-298, D98/112, T1.1/5.2. Check approval, ownership, HEAD, index and working tree against the pinned original baseline, then each verified exact operator commit. A clean foreign commit before writer one fails even after reload. A gap in the writer sequence fails Integration. |
| SQLite WAL | PARTIALLY RESOLVED | O7-22, D39-45, T1.2. Unsupported or unverifiable state must preserve directory entries and bytes, including absent WAL/SHM and existing recovery files. The header shortcut is limited to stores without recovery files. Ordinary recovery remains underspecified. |

## Blocking finding - current-schema crash recovery

D41 permits recovery only after verification. D43 leaves the verification path open when recovery files affect the effective version. O16-17 permits refusal and T1.2 mentions crash reload without requiring a successful WAL case. An implementation could reject every nonempty WAL and pass the explicit refusal cases. A valid current store with the latest committed project hold still in WAL would then be impossible to reopen after a crash.

Before accepting 1.2, require a non-mutating way to establish the effective committed version for ordinary recoverable stores under the canonical lock. Distinguish genuinely unverifiable state from the mere presence of sidecars. Allow normal recovery on the original only after verification. Specify these paired acceptance cases in O, D and T1.2.

- Crash after committing a hold to a current store before checkpoint. Reopen with a valid WAL and missing SHM. Recover the committed hold and deny dispatch because of that hold. A blanket refusal fails this test.
- Keep a current main header but put an unsupported committed version in WAL. Reject without opening the original for recovery, creating SHM, changing names or bytes, or dispatching. Retain the existing absent-sidecar and ambiguous-state refusals.

## Implementation readiness and validation

Offline work can proceed after scoped architecture approval. Keep store admission acceptance pending the recovery case above. Worker isolation qualification remains mandatory before live dispatch. No compatibility, migration or historical continuation work is needed.

Static traceability review only. Reused the unchanged Revision 3 strict OpenSpec results (named change passed, all 5 passed) and the prior SQLite read-only sidecar observation. OpenSpec lists 0/18 tasks complete. The paired cases are proposed acceptance criteria, with no runtime verification claimed.
