# Workflow orchestration delta

## MODIFIED Requirements

### Requirement: State schema validation

The runner SHALL support one canonical versioned WAL store. Before SQLite opens the original it SHALL verify the committed version including WAL without changing original files. It SHALL exclude concurrent mutation and substitution under the canonical lock through open and recovery. It SHALL support recovery of current stores and refuse unsupported or unverifiable stores without fallback or dispatch. It SHALL verify root and integrity before granting authority.

#### Scenario: Initialize a store only on explicit create

- **WHEN** the runner receives an explicit create at an eligible root with an absent, unambiguous store and no orphan recovery files
- **THEN** it may initialize the canonical store. No other request or conflicting state permits initialization.

#### Scenario: Open state with an unsupported version

- **WHEN** the canonical database declares a different version
- **THEN** the runner reports the path, detected version and supported version before writable open. It starts no work and changes no database or recovery file.

#### Scenario: Refuse an unsupported WAL database without side effects

- **WHEN** admission finds a WAL-mode database with an unsupported version, with or without sidecars, or cannot verify its version without writes
- **THEN** admission refuses before dispatch and leaves the database directory entries and the bytes of the database and recovery files unchanged.

#### Scenario: Recover a current store with a committed hold in WAL

- **WHEN** a current-schema store has an uncheckpointed committed hold after process termination, a valid nonempty WAL, and no SHM
- **THEN** admission verifies the effective version and recovers the original under the same lock. Reload sees the committed hold and denies dispatch because of that hold.

#### Scenario: Refuse an unsupported committed WAL version despite a current main header

- **WHEN** the main header declares the supported version, WAL commits an unsupported version, and SHM is absent
- **THEN** admission reports the effective unsupported version before SQLite opens the original. It denies dispatch and preserves all file names and bytes, including the absence of SHM.

#### Scenario: Open corrupt state

- **WHEN** the database is corrupt, belongs to another root, or an existing run lacks its database or has orphan sidecars
- **THEN** the runner reports the problem without writing, creating a replacement database, selecting another store, or calling an adapter.

#### Scenario: Reopen an inconsistent execution history

- **WHEN** saved history records a stage before its required stages or approvals, or records execution after a terminal outcome
- **THEN** the runner rejects it without writes or dispatch.

### Requirement: Recovery without replay

The runner SHALL persist a start and intent before the relevant external boundary. Unknown outcomes or effects SHALL block project dispatch. Recovery SHALL verify attributable production, complete checkpoints, current evidence and effects before success. It SHALL resolve the named attempt without redispatch. Closing or stopping work SHALL NOT clear an unknown effect.

#### Scenario: The process stops before recording the result

- **WHEN** an operator opens or advances a run with an unresolved start
- **THEN** the runner reports the interruption and invokes neither the stage nor its dependents.

#### Scenario: Switch runs after an interruption

- **WHEN** the original process released the project lock but an earlier run still has an unresolved start or effects
- **THEN** advance in another run for that root refuses dispatch, even if the earlier attempt or run has closed.

#### Scenario: Recover with missing or invalid evidence

- **WHEN** an operator supplies files or a stopped-work assertion without the trusted completion proof or required effect evidence
- **THEN** the runner refuses success. A verified failure or stop preserves unresolved effects.

#### Scenario: Recover with verified evidence

- **WHEN** an interrupted attempt has a complete trusted checkpoint and its current inputs, checkout, ownership, outputs, and effects all verify
- **THEN** the runner records the original outcome once without replay. A typed negative Quality Gate remains a product failure and activates no positive evidence.

### Requirement: Supervised sequential execution

Each explicit advance SHALL execute at most one eligible stage in saved plan order and return its outcome. Dependencies SHALL be current. Agent stages SHALL use the current common execution contract. Failed or timed-out stages SHALL block progression unless an eligible operator authorization creates a new slot. Plan preview SHALL have no execution side effects.

#### Scenario: Advance a ready agent stage

- **WHEN** the operator advances a run whose next agent stage has satisfied dependencies and worker admission
- **THEN** the runner uses the saved role, dispatches once in the admitted project context, records the outcome, and returns control.

#### Scenario: Another stage becomes eligible

- **WHEN** the current stage completes and a dependent becomes ready
- **THEN** the dependent waits for another explicit advance.

#### Scenario: Attempt to start an out-of-order stage

- **WHEN** a caller attempts to start a stage before its turn or before its prerequisites are current
- **THEN** the runner rejects the transition without starting work or saving an attempt.

#### Scenario: A deterministic gate lacks a passing result

- **WHEN** a required check fails or has no configured trusted handler
- **THEN** the gate remains unsatisfied and the runner starts no dependent stage.

### Requirement: Classify new supervised SDLC plans before validating their contract

The runner SHALL classify plans at creation and reload from declarations and reserved SDLC markers. Each reserved stage ID, role, artifact ID, gate ID or authority marker independently excludes generic classification, including in skipped stages and conditional edges. Planning SHALL preserve the shipped SDLC declaration. Unknown or conflicting declarations SHALL be rejected.

#### Scenario: Detect SDLC intent from a reserved marker

- **WHEN** an active or skipped stage uses any reserved SDLC marker, including the `release` ID, the `release-engineer` role, or a reserved release authority artifact
- **THEN** the plan is treated as SDLC regardless of its name.

#### Scenario: Reject an inconsistent or absent Code Review stage

- **WHEN** a plan classified as SDLC lacks an active canonical Code Review agent or uses either reviewer identifier inconsistently
- **THEN** admission fails before writes or dispatch.

#### Scenario: Reject a conflicting generic declaration

- **WHEN** a generic declaration retains a reserved SDLC marker
- **THEN** admission fails before writes or dispatch.

#### Scenario: Refuse a standalone Release stage

- **WHEN** a plan declares itself generic and contains a `release` stage with role `release-engineer` and lacks mandatory SDLC dependencies
- **THEN** creation and reload refuse admission before persistence or dispatch. The ID, role and reserved Release artifact IDs each exclude generic classification on their own.

#### Scenario: Create a generic orchestration run

- **WHEN** a current, valid generic plan has no SDLC declaration or reserved marker
- **THEN** the runner can admit it under the current generic contract without granting SDLC feedback routes.

## ADDED Requirements

### Requirement: Attributable agent production evidence

The runner SHALL require trusted attempt-bound dispatch and attributable completion evidence and a runner-sealed manifest before recording or using agent success. The seal SHALL bind exact input producers, checkout, ownership and complete output evidence. It SHALL apply the same rules to direct completion, recovery, and reload.

#### Scenario: Fabricate post-crash QA files

- **WHEN** the runner stopped after saving the start but before dispatch and someone writes QA files with correct identities and digests
- **THEN** the files cannot establish execution or recovered success. No active output is created.

#### Scenario: Completed execution loses its outcome commit

- **WHEN** a genuine completed agent execution has a complete trusted seal and publication checkpoint before the outcome transaction fails
- **THEN** the runner can close the same attempt only after revalidating its effects, ownership, inputs, checkout and complete outputs. A seal without a complete group grants no authority.

### Requirement: Current deterministic gate pass evidence

The runner SHALL record and verify the current typed, versioned passing checkpoint with exact attempt, input, and output evidence. The same validator SHALL apply at recording, reload, recovery and use. An unsupported or unversioned checkpoint SHALL NOT authorize work.

#### Scenario: Open an unsupported deterministic gate checkpoint

- **WHEN** a claimed pass uses an unsupported format
- **THEN** the runner rejects it without activating or converting it.

#### Scenario: Recover after the current pass was saved

- **WHEN** an interrupted attempt has a verified current-format pass and complete matching evidence
- **THEN** recovery can accept the same pass without replaying the handler.

### Requirement: Authoritative baseline-to-candidate review evidence

Integration SHALL publish a deterministic full comparison of the recorded source baseline and verified candidate. The comparison SHALL identify both commits and cover additions, edits and deletions. Code Review SHALL require it and the matching integrated revision. Missing or changed evidence SHALL block dependent work.

#### Scenario: Review changes spanning several commits

- **WHEN** the candidate spans multiple commits and a file was deleted before the final commit
- **THEN** the comparison includes the deletion and all remaining baseline-to-candidate changes.

#### Scenario: Review a matching baseline and candidate tree

- **WHEN** the baseline and candidate trees match in a workflow where that outcome is allowed
- **THEN** Integration publishes both commit identities and an empty difference.

### Requirement: Validate the current SDLC plan at admission

The shared create and reload boundaries SHALL verify effective scope, stage and role identities and kinds, unique producers, controlled publication, trusted check identities, required approval and artifact edges, ordering and applicable rechecks. Integration SHALL alone produce the revision and diff that Code Review requires. Invalid plans SHALL grant no execution authority.

#### Scenario: Reject an incomplete new SDLC plan

- **WHEN** a direct caller omits a producer, dependency, required binding, or active check from a scoped SDLC plan
- **THEN** creation fails before persistence or dispatch.

#### Scenario: Reject an early Release plan

- **WHEN** Release is placed before Testing and depends only on Integration and the revision
- **THEN** create and reload refuse the plan, even if the revision binding is valid. No adapter is called.

#### Scenario: Reject weakened review or check execution

- **WHEN** a plan clears Code Review's controlled response contract, skips an applicable reviewer, or substitutes a required deterministic handler
- **THEN** no corresponding execution or downstream authority is granted.

### Requirement: Deterministic lifecycle authority

The runner SHALL derive the active iteration, execution slot, input producers, approval use, invalidation and allowances from a fixed saved contract and ordered typed records. It SHALL enforce one linear iteration chain, one eligible successor per repeat and one claim per authorization. It SHALL reject invalid links, overlapping attempts, incompatible outcomes and illegal transitions before mutation or dispatch.

#### Scenario: Contradictory records appear to give a valid active status

- **WHEN** a retry has two accepted successors, a child iteration branches from the wrong parent, attempts overlap, or a checkpoint or input refers to a foreign, future or orphan producer
- **THEN** the runner refuses authority even if the last status appears valid.

#### Scenario: Superseded dependent used an approval

- **WHEN** a failed or superseded attempt already relied on an upstream approval
- **THEN** the record of that use remains authoritative for decision replacement rules. A new iteration cannot reopen the decision.

### Requirement: Atomic supervised authorizations

The runner SHALL bind request identity to run, operator and canonical intent. It SHALL return the original response for an exact duplicate before stale-token rejection and refuse a conflicting duplicate. A new request SHALL compare-and-set against the current inspected authority under lock. Authorization SHALL NOT dispatch work.

#### Scenario: Repeat a request after the run has progressed

- **WHEN** the original operator repeats the same request after the authorization was consumed
- **THEN** the runner returns the original authorization without spending budget again or recreating an execution slot.

#### Scenario: Competing requests reuse a predecessor

- **WHEN** two keys or callers try to authorize the same eligible predecessor or two advances try to consume one authorization
- **THEN** at most one authorization and claim succeed. Stale or conflicting requests cause no additional attempt or spend.

#### Scenario: Remediation authorization is interrupted

- **WHEN** a failure occurs during the transaction that records a correction
- **THEN** callers observe either the old state or the authorization, allowance spend, child iteration, revised schedule and invalidation together. No Python or CLI entry point exposes the partial transition.

### Requirement: Verified execution effects and project holds

The runner SHALL record versioned attempt-bound intent and observations for external boundaries and effect domains. It SHALL clear a domain only with trusted evidence of exclusion or attributable terminal status. A project hold SHALL survive a closed outcome, restart, stop or exhaustion. Reconciliation SHALL append evidence without editing the prior outcome.

#### Scenario: Preflight ran but the prompt never started

- **WHEN** a launch failure or timeout establishes no prompt submission but preflight or plugin effects remain unknown
- **THEN** the project remains held. A stopped flag, arbitrary file or local CLI exit cannot clear it.

#### Scenario: Closed timeout with an uncertain remote operation

- **WHEN** the operator stops the run or retries are exhausted while the provider operation remains unknown
- **THEN** another run at the same canonical root cannot dispatch. A root alias or new run ID does not clear the hold.

### Requirement: Supervised technical retry

Only eligible technical failures and timeouts SHALL qualify for retry. At authorization and claim the runner SHALL verify finality, current inputs, budget and proof that hazardous effects were excluded or state is safe for repetition. Completion or hold clearance alone SHALL NOT qualify. Retry SHALL start a fresh attempt in the same stage and iteration. Product verdicts, permanent failures and unresolved effects SHALL NOT qualify.

#### Scenario: Retry a verified pre-execution failure

- **WHEN** a trusted observation proves a temporary failure before any external process or provider call and the inputs still verify
- **THEN** authorization schedules the same slot and a later explicit advance can start it once. The prior outcome remains immutable.

#### Scenario: A completed external Release action has a local output failure

- **WHEN** trusted evidence settles the external Release effect, but the action completed before a local output failure
- **THEN** the runner may clear the settled hold and SHALL refuse retry at authorization and claim. There is no repeated external call.

#### Scenario: A partial import leaves the start state unrestored

- **WHEN** all operations have ended but a partial canonical import still differs from the verified start
- **THEN** the runner preserves partial work and refuses retry until it verifies exact restoration and safe repetition.

#### Scenario: Retry allowance is exhausted

- **WHEN** either the stage or run allowance is spent
- **THEN** the runner refuses with no new spend, attempt, replay or hold clearance.

### Requirement: Restricted worker access

Before agent dispatch the runner SHALL require a qualified worker boundary. Canonical database, lock, parent directories, receipts, original files, Git metadata and retained snapshots SHALL be protected from worker writes. Workers SHALL receive verified read-only inputs and bounded writable attempt outputs. Only the runner SHALL import or publish verified results.

#### Scenario: Restricted worker tries to modify protected evidence

- **WHEN** the worker attempts an overwrite, rename, link replacement, deletion or access through an alternate handle or process
- **THEN** the boundary prevents the mutation. If the boundary cannot be verified, dispatch is refused.

### Requirement: Complete attempt publication and original bindings

The runner SHALL reserve fresh output paths, preserve prior originals, verify complete groups and activate bindings only with a committed success. It SHALL provide an original artifact index with exact producer and purpose. Missing, aliased, partial or conflicting files SHALL NOT supply current evidence. Historical bindings SHALL remain inspectable without granting dispatch authority.

#### Scenario: A review pair is only partly published

- **WHEN** one file is missing or the full trusted checkpoint is absent after interruption
- **THEN** neither member can satisfy a dependent. Existing bytes are preserved and publication is not replayed.

#### Scenario: An ambient map points to an old report

- **WHEN** the root mapping or an embedded path differs from the authoritative binding
- **THEN** the runner resolves only the verified original and current output paths. The stale path cannot satisfy recovery or completion.

### Requirement: Current report set and typed product verdict

QA and applicable reviews SHALL use one versioned strict result schema with exact producer and candidate identity, Boolean decision, and unambiguous disposition. Every false result SHALL bind distinct nonempty original findings. Quality Gate SHALL validate the entire required set before granting a pass or recording an actionable product failure. Blocked or unrun checks grant neither.

#### Scenario: QA contains duplicate decision keys

- **WHEN** the report repeats a decision key in either order or supplies an invalid Boolean or identity
- **THEN** production, recovery, reload and Quality Gate refuse that report.

#### Scenario: A valid QA defect is followed by invalid evidence

- **WHEN** QA reports an actionable defect but applicable Security Review is malformed, blocked, stale or missing its original result pair
- **THEN** no typed remediation authorization or passing gate can be created.

### Requirement: Supervised product remediation and original delivery

Only a verified typed negative Quality Gate for the active candidate SHALL allow operator remediation. The target SHALL be permitted by every actionable feedback source and have approved ownership. The runner SHALL deliver complete original findings and results, failed revision and diff, prior implementation evidence, approved inputs, immutable plan and trusted outputs.

#### Scenario: Complete Code Review feedback permits Backend

- **WHEN** the run records a typed negative Quality Gate and every required source and approval verifies
- **THEN** inspection shows the original feedback and eligible target. Dispatch uses the original pair with the approved implementation role and grants feedback data no path or role authority.

#### Scenario: Unsupported target, early review result or exhausted iteration limit

- **WHEN** the operator requests remediation without a typed negative Quality Gate, with incompatible target sets or no writer, or after the iteration limit
- **THEN** authorization and dispatch are refused and the original findings remain available.

### Requirement: Complete ownership and clean source boundaries

Before dispatch the runner SHALL verify ownership, exact HEAD, index and a clean working tree. The first initial writer SHALL start at the approved original baseline. Each later initial writer SHALL start at the prior writer's verified operator commit. Remediation SHALL start at the failed candidate. The runner SHALL check the full owned delta at completion and Integration, require the final verified operator commit at Integration, and preserve partial and unrelated work in recovery.

#### Scenario: An unrelated commit appears before the first writer

- **WHEN** the clean HEAD differs from the recorded approved baseline, even if the new commit descends from it
- **THEN** the first writer is refused before dispatch. Reload cannot adopt the new HEAD. Integration refuses an initial candidate containing changes outside the verified writer commit sequence.

#### Scenario: Valid correction includes an unauthorized extra file

- **WHEN** a clean candidate fixes the defect but also changes an unmapped, shared, or unrelated path or changes an unsupported link or mode
- **THEN** completion or Integration is refused and no new candidate becomes current.

#### Scenario: Carry an unchanged owned file

- **WHEN** a verified correction changes an owned subset and keeps another owned file unchanged
- **THEN** the unchanged file can retain exact prior provenance and the implementation report must be fresh. A file restored to baseline counts relative to the failed tree.

#### Scenario: Source checkpoint restoration stops midway

- **WHEN** HEAD, index, tracked or untracked state has not been verified after a partial import or restore
- **THEN** the hold remains in place and unrelated data is preserved. Another writer cannot start.

### Requirement: Iteration-specific quality and release evidence

Remediation SHALL supersede affected authority before dispatch and require a changed clean descendant of the failed commit, a new baseline diff, and fresh applicable checks, Release and approval. The runner SHALL independently verify the active candidate and transitive producer chain at Release, recovered completion, approval and run completion. The Release check SHALL apply regardless of plan classification.

#### Scenario: A generic plan presents a plausible release candidate

- **WHEN** a caller requests Release dispatch or recovered success under a generic classification with a candidate file and no trusted current Quality Gate
- **THEN** the Release check refuses the operation and grants no authority.

#### Scenario: Earlier positive result or approval is replayed

- **WHEN** an older report, pass or release receipt is substituted for the active candidate
- **THEN** Release, recovered success and approval stay blocked, even if historical paths or bytes are restored.

#### Scenario: A required early approval has become stale

- **WHEN** the original inputs, review identity or approval receipt used for remediation is missing, changed or invalidated
- **THEN** there is no authorization or dispatch under that approval. A remediation receipt cannot act as reapproval.

### Requirement: Supervised lifecycle inspection

The runner SHALL expose read-only current iteration, eligibility, blockers, limits, effect holds, history, and active or invalidated bindings and approvals. Inspection SHALL NOT mutate records, clear holds, or launch an adapter.

#### Scenario: Inspect after restart

- **WHEN** the operator inspects a run blocked for retry or product remediation after restart
- **THEN** inspection reports the current slot, original predecessor evidence, applicable hold or route, and remaining limits without altering the run.

## REMOVED Requirements

### Requirement: Persisted agent production evidence

**Reason**: Earlier agent recovery semantics are retired under the pre-release policy. Source attribution remains required.

**Migration**: Use Attributable agent production evidence for all runs supported by the current runner.

### Requirement: Versioned deterministic gate passes

**Reason**: Inspection support for unversioned passes is retired. Typed version checks still apply.

**Migration**: Use Current deterministic gate pass evidence for recording, recovery and use.

### Requirement: Original baseline-to-candidate review evidence

**Reason**: Historical plan inspection is retired. The full Git comparison and required review handoff remain.

**Migration**: Use Authoritative baseline-to-candidate review evidence for the current SDLC plan.

### Requirement: Validate the SDLC review handoff at run creation

**Reason**: Revision-only historical SDLC execution is retired. Admission verifies the full current contract.

**Migration**: Use Validate the current SDLC plan at admission at creation and reload.
