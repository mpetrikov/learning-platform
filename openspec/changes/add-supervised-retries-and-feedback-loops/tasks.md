# Tasks

Human architecture approval for Revision 4 is recorded in the [review response](architecture-review-response.md). Use only disposable data and offline fixtures for these tasks. Preserve all bound run evidence. Reconcile this tracker after supervised implementation closes.

## 1. Plan admission and current state

Dependency is architecture approval. Accept when the same validated current contract governs create and reload. Review malformed-plan refusals, SQLite admission, and history derivation before enabling lifecycle mutation.

- [ ] 1.1 Validate effective scope, exact stage and role kinds, unique producers, approvals, artifact edges, controlled reviews, trusted check identities, ordering, routes and persisted limits at shared create and reload. Exercise both scope matrices, generic control tests, direct early Release before Testing, a cleared reviewer contract, substituted checks, skipped applicable review and reserved-marker relabeling. Exercise standalone Release with an explicit generic declaration and missing dependencies at create and reload. Vary the Release stage ID, role and authority artifacts independently and include skipped stages and conditional inputs. Verify baseline and ownership authority are retained in the plan. Verify zero writes and adapter calls on refusal.
- [ ] 1.2 Replace current state with one explicit schema at the canonical path and derive authority from fixed plan and typed records. Exercise version refusal with unchanged DB and sidecars, missing and ambiguous state, lock aliases, crash reload, linear iterations, one slot, illegal predecessors and claims, overlapping attempts, foreign or future records, incompatible outcomes and post-terminal starts. Compare exact file names and bytes for an unsupported WAL-mode database with absent sidecars and with existing recovery files. Include ambiguous effective version refusal and verify both paths leave the originals untouched. Verify holds and whole-history approval use.
  - Recover a current store after a process exits abruptly following a committed hold with no checkpoint. Require a nonempty WAL and absent SHM at admission. Verify reload succeeds, the hold is recovered, and the hold itself blocks dispatch.
  - Checkpoint a supported main header, then commit an unsupported `user_version` only to WAL and leave SHM absent. Verify admission reports the WAL version before any SQLite open on the original. Compare directory entries and file bytes and verify zero dispatch.
  - Verify uninterrupted exclusive lock coverage across preflight and original recovery. Exercise competing access through a root alias and refusal on source replacement or an unverifiable recovery set.
  - After Stage 1 implementation, independently review the WAL preflight and recovery code and both paired acceptance results. This checkpoint is required to accept Stage 1.

## 2. Worker boundary and trusted production

Depends on 1. Accept when only a qualified worker can dispatch and only complete verified outputs activate. Review denied access and provenance before using any agent stage with real credentials.

- [ ] 2.1 Qualify the approved restricted-worker design on disposable WSL data. With a real local restricted worker and fake credentials, test denial of protected writes, rename or link swaps, transient replacement, deletion, inherited handle and socket access, WSL host paths and surviving descendants. Verify read-only originals, owned output transfer, protected Git metadata and runner state. Record OpenCode preflight, credential and provider capability prerequisites. Keep live dispatch gated until qualified. Offline work on the other stage 2 tasks and fixture-based verification can proceed while qualification is pending.
- [ ] 2.2 Reserve fresh attempt and receipt paths, implement the verified originals index, and retain source snapshots and Git objects. Test path aliases and collisions, stale ambient and embedded paths, attempt-local staging, historical reads after source changes and Git collection, and retention of partial bytes.
- [ ] 2.3 Implement one attributable completion and sealed publication contract for all agent outputs and trusted check checkpoints. Test no-dispatch crashes, forged post-crash QA files, genuine sealed execution before SQLite outcome commit, partial pair publication and missing inputs. Ensure only a complete checkpoint plus verified effects can recover.

## 3. Technical retry and effect clearance

Depends on 1 and 2. Accept when verified safe technical failures can earn fresh attempts while uncertain effects hold the project. Review the OpenCode eligibility and observation matrix before enabling retry.

- [ ] 3.1 Add versioned phase intents and effect observations around preflight, prompt, worker completion and publication. Test verified pre-call failure, preflight/plugin effects, network failure, malformed reviewer output, invalid adapter object, late timeout, surviving child, partial local effects and uncertain Release delivery. Confirm a CLI exit, flag or arbitrary file cannot clear a domain.
- [ ] 3.2 Implement same-slot retry authorization with exact duplicate lookup before stale-token checks, compare-and-set for new requests, one eligible successor and one claim. Test conflicting keys, duplicate after progress, competing advances, both retry caps, and stale inputs. Verify no extra spend or dispatch. At authorization and claim, refuse a completed external Release action followed by a local output failure and a terminal partial import without exact restoration. Test hold clearance independently of retry eligibility.
- [ ] 3.3 Implement attempt-specific resolution and append-only clearance facts for finished attempts. Inject crashes before dispatch, after launch and after completion handoff. Verify stop and exhaustion preserve unknown holds across runs and restarts. Recover no execution by replay.

## 4. Verified feedback and read-only eligibility

Depends on 1 and 2. Accept when a complete report set yields an unambiguous gate verdict and an original feedback context. Review report authority and target intersection. Read-only eligibility is the only remediation entry point at this checkpoint.

- [ ] 4.1 Use one strict versioned schema across QA and controlled reviews. Validate all applicable pairs before a typed Quality Gate decision. Cover both duplicate-key orders, wrong identities, false with missing findings, blocked or unrun checks, negative QA with malformed Security Review, a missing last pair, and recovery of a verified negative as failure only.
- [ ] 4.2 Add read-only route and budget inspection and the verified original request context for Backend and Frontend. Exercise incompatible target sets, no applicable writer, UI approval, security feedback, original result and findings delivery, and attempts to substitute scope, permissions or paths through feedback. Verify original plan, diff, approval and role bindings. Expose no Python or CLI remediation mutation here.

## 5. Atomic remediation and candidate verification

Depends on 3 and 4. Build 5.1 behind the shared admission gate until the checks from 5.2 and 5.3 are in place. Accept when no stale authority survives correction and the new candidate earns all its evidence. Review the transaction, complete source delta and independent Release check.

- [ ] 5.1 Implement the single remediation transaction for authorization, budget, child iteration, revised schedule and dependency and approval invalidation. Enable its service and CLI mutation only with the complete transaction and prerequisites. Test crash before and after commit, duplicate and stale requests, competing targets, interrupted remediation and preservation of the same original context by a technical retry.
- [ ] 5.2 Enforce exclusive ownership and a clean operator commit between writers and before Integration. Test additions, deletion, rename endpoints, extra unmapped or shared changes, links and modes, unchanged sibling files, reversion to baseline, alternating targets, wrong ancestry, and interrupted import or restoration of HEAD, index, tracked and untracked state. Test a clean unrelated commit before the first writer and a forged initial candidate with a gap in the writer commit sequence. Verify authority, HEAD, index and working tree at admission, reload and Integration as applicable. Independently compare the original-baseline-to-candidate diff.
- [ ] 5.3 Require fresh QA, applicable reviews, gate evidence, Release outputs and approval for every new candidate. Apply the independent candidate check at dispatch, recovery, final decision and completion. Test stale positive files, restored old receipts, wrong producers, direct early Release, a Release authority marker in a generic plan with a plausible candidate file and no trusted Quality Gate, missing applicable check, and transitive checkout drift. Confirm no Release call and no accepted final decision on refusal.

## 6. Operator CLI and guide

Depends on 1 to 5. Accept when the ordinary CLI and Python entry points enforce the same authority. Review reason codes, stable inspection output, one-stage advance, and documented recovery and commit boundaries.

- [ ] 6.1 Wire read-only eligibility and history views, including current iteration, ignored stale references, blocked effects, budgets and invalidated decisions. Test across processes and on refused state. Assert no inspection writes, reconciles or dispatches.
- [ ] 6.2 Wire authorization and resolution to the validated transactions and update the operator guide. Exercise request IDs, sealed proof and effect references, exact commit preconditions, approval receipt reconciliation, unsupported schema diagnostics and normal advance outcomes. Confirm the exposed remediation mutation has all prerequisites from 5.

## 7. Offline integration and independent verification

Depends on 1 to 6. Accept when ordinary entry points pass the full current-contract workflow and adversarial suite. Review deterministic run evidence before any fresh live E2E.

- [ ] 7.1 Run a disposable Backend fixture through safe technical retry, negative gate, Backend correction, distinct candidate, fresh QA and review, passing gate, Release and new approval. Reload across advances and verify both diffs, original approvals and history, output digests and adapter counts.
- [ ] 7.2 Run scoped Frontend and full-stack fixtures with UI, security, alternating owners and interrupted second correction. Verify holds, stale evidence refusals, no-writer behavior, exhausted allowances, one-stage progression, immutable history and no fail-open Release.
- [ ] 7.3 Run the offline Harness suite, static checks, both planning scope matrices and strict OpenSpec validation. Record fixture scope, observed outcomes and security qualification evidence for independent review.

## Workflow follow-up

- Run a fresh real-provider E2E after the lifecycle and worker qualification are approved and verified. Preserve the recorded Todo E2E database and artifacts as historical evidence.
