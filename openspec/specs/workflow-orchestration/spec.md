# workflow-orchestration Specification

## Purpose

Run a planned SDLC workflow one stage at a time under operator control. Keep progress and decisions available after an interruption.

## Requirements

### Requirement: Durable project run state

Each run SHALL be bound to one explicitly supplied project root and a fixed plan. The harness SHALL save its stage states and evidence across process restarts. It SHALL reject a different project root.

#### Scenario: Reopen a run from another directory

- **WHEN** an operator inspects a saved run using its original project root
- **THEN** the saved plan, stage states, and evidence are available without starting a stage.

#### Scenario: Supply a different project

- **WHEN** the supplied root differs from the root saved for the run
- **THEN** the harness rejects the operation before changing state or calling an adapter.

### Requirement: State schema validation

The run store SHALL use an explicit schema version. The harness SHALL verify the version and integrity of existing state before using it. An unreadable or corrupt database, an unsupported version, or missing state for an existing run SHALL block writes and dispatch. The harness SHALL report the cause and preserve existing state for recovery.

#### Scenario: Open state with an unsupported version

- **WHEN** the database declares a schema version that the runner does not support
- **THEN** the runner reports the stored and supported versions and starts no work. The existing state remains available for recovery.

#### Scenario: Open corrupt state

- **WHEN** the database cannot be read or its stored schema or run records fail validation
- **THEN** the runner reports the state problem and stops before writing or calling an adapter. It does not create a replacement database.

#### Scenario: Reopen an inconsistent execution history

- **WHEN** saved history records a stage before an earlier required stage or approval completed, or records execution after a terminal outcome
- **THEN** the runner rejects the state and preserves it for inspection and recovery. No stage starts.

### Requirement: Project-level execution lock

All runs for the same canonical project root SHALL share one exclusive mutation lock. The runner SHALL hold it from the eligibility check through external work and the outcome commit. A conflicting operation SHALL report that the project is busy and SHALL NOT dispatch or change state.

#### Scenario: Advance another run in the same project

- **WHEN** one process is executing a stage and another requests advance for a different run of the same project
- **THEN** the second process reports that the project is busy and makes no adapter call, even when it reached the root through a path alias.

#### Scenario: Advance a run in a different project

- **WHEN** another project holds its own lock
- **THEN** that lock does not block advancement in the current project.

### Requirement: Recovery without replay

The runner SHALL record that an attempt is in progress before starting external work. If its outcome is missing after interruption, the attempt SHALL block dispatch across runs for that project. The operator SHALL confirm the earlier work has stopped before recording verified completion or ending the run. Recovery SHALL NOT dispatch that attempt again.

#### Scenario: The process stops before recording the result

- **WHEN** an operator opens or advances a run with an unresolved attempt
- **THEN** the runner reports the interruption and invokes neither that stage nor its dependents.

#### Scenario: Switch runs after an interruption

- **WHEN** the original process has released the project lock but its interrupted attempt is unresolved
- **THEN** an advance in another run for that project reports the unresolved attempt and starts no stage.

#### Scenario: Recover with missing or invalid evidence

- **WHEN** an operator confirms prior work stopped and requests completion with missing, changed, or mismatched evidence for the interrupted attempt
- **THEN** the runner refuses completion and keeps the project blocked. For a deterministic gate, the runner requires a verified passing result for that attempt and its recorded inputs and outputs.

#### Scenario: Recover with verified evidence

- **WHEN** an operator confirms prior work stopped and the saved attempt, current inputs, and all required outputs pass the same evidence checks as normal completion
- **THEN** the runner records verified completion for the original attempt. It makes no agent call and repeats no side effects.

### Requirement: Supervised sequential execution

Each explicit advance SHALL execute at most one eligible stage in the saved plan order and return its outcome to the caller. Dependencies SHALL be complete before execution. The runner SHALL use the common execution contract for agent stages. Failed or timed-out stages SHALL block progression. Previewing a plan SHALL remain free of execution side effects.

#### Scenario: Advance a ready agent stage

- **WHEN** an operator advances a run whose next agent stage has satisfied dependencies
- **THEN** the runner calls the selected adapter once with the stage role and project root, records the outcome, and returns control to the operator.

#### Scenario: Another stage becomes eligible

- **WHEN** the stage completes and a dependent stage is ready
- **THEN** the current advance returns and the dependent stage waits for a new explicit advance.

#### Scenario: Attempt to start an out-of-order stage

- **WHEN** a caller tries to start a stage before its turn or before its prerequisites are complete
- **THEN** the runner rejects the transition without saving an attempt or starting work.

#### Scenario: A deterministic gate lacks a passing result

- **WHEN** a required check fails or has no configured handler
- **THEN** the gate stays unsatisfied and the runner starts no dependent stage.

### Requirement: Original artifact handoffs

The runner SHALL link each required input to its original artifact under the project root. It SHALL check input paths and evidence before dispatch. A stage SHALL complete only when its expected output evidence is valid. Missing or changed evidence SHALL block stages that rely on it.

#### Scenario: Review uses the integrated revision

- **WHEN** a review stage needs the integration output
- **THEN** the runner provides the original evidence for the integrated revision and blocks dispatch if that evidence is missing or stale.

### Requirement: Project-supplied artifact mapping

The runner SHALL use one declarative mapping format across projects. Projects SHALL supply their own bindings from workflow artifact IDs to project-relative file paths or revision evidence. The runner SHALL save the validated bindings with the run. Missing or invalid bindings for a stage SHALL block that stage.

#### Scenario: Use the same workflow in two projects

- **WHEN** two projects supply different file paths for the same workflow artifact ID
- **THEN** each run resolves the original files inside its own project root using the same mapping format.

#### Scenario: A binding is missing or escapes the project

- **WHEN** a required artifact has no valid binding, or a bound path resolves outside the project root
- **THEN** the runner blocks the affected stage and reports the artifact ID before dispatch.

### Requirement: Deterministic gate evidence validity

The runner SHALL save the inputs and outputs of each passing deterministic gate. It SHALL revalidate them before allowing direct or indirect dependents to proceed and before reporting completion.

#### Scenario: An original review report changes after quality verification

- **WHEN** a report used by a successful quality gate is missing or changed before release, even if release does not list the report directly
- **THEN** the runner records the gate as stale and blocks release. Restoring the report does not replay the gate or erase its invalidation.

### Requirement: Integrated candidate verification

Integration SHALL verify the candidate against the recorded source baseline and applicable implementation evidence. QA and reviews SHALL receive the same verified commit.

#### Scenario: No implementation is in scope

- **WHEN** the current clean checkout differs from the recorded baseline and no implementation stage applies
- **THEN** the integration gate fails and records no candidate.

#### Scenario: The candidate lacks applicable implementation work

- **WHEN** the clean checkout has no verified link to the baseline or its committed contents do not include the declared changes from every applicable implementation
- **THEN** the integration gate fails and starts no QA or review stage.

### Requirement: Independent report identity

QA and each applicable review SHALL provide a distinct report with the expected artifact, producer stage, attempt, and integrated revision. The quality gate SHALL verify those fields and require a passing result from every applicable report.

#### Scenario: One file represents several independent reports

- **WHEN** report bindings share a file through a common path or file alias, or one report claims the identity of a different stage or attempt
- **THEN** the runner rejects the evidence. The quality gate stays unsatisfied.

### Requirement: Output production evidence

The runner SHALL verify that each required generated output belongs to the current attempt. The runner SHALL verify the exact content of any existing original that the artifact contract allows the stage to reuse.

#### Scenario: The adapter succeeds without producing a required report

- **WHEN** a stage finishes successfully and an unchanged generated report from earlier work already exists at the output path
- **THEN** the runner rejects that report and blocks the dependent stages.

### Requirement: Safe publication of harness artifacts

Files that the harness generates SHALL be published as complete files. Publication SHALL preserve inputs and unrelated existing files. A dependent SHALL proceed only after the outputs match their saved evidence and the producing result is committed.

#### Scenario: A deterministic output conflicts with an existing file

- **WHEN** a gate output points to an input or to an existing file with different content
- **THEN** the runner reports the conflict and preserves the existing file. The gate stays unsatisfied.

### Requirement: Runtime human approval

An approval gate SHALL wait for an explicit human decision. The runner SHALL save the decision, operator identity, time, and the exact evidence reviewed. Rejection or changed evidence SHALL block dependent stages. Recording a decision SHALL NOT start another stage.

#### Scenario: Wait for a decision

- **WHEN** the next ready stage is an approval gate
- **THEN** the runner shows the evidence to review and makes no agent call.

#### Scenario: Approve and then change the evidence

- **WHEN** an approved artifact changes before a dependent stage starts
- **THEN** the approval cannot satisfy that dependency and the runner blocks dispatch.

#### Scenario: Restore evidence after invalidation

- **WHEN** a mutating operation has recorded stale approval evidence and the original bytes are later restored
- **THEN** dependent dispatch stays blocked until a fresh decision is recorded against valid evidence.

### Requirement: Approval decision history

The runner SHALL preserve prior approval decisions and invalidations. It SHALL prevent a new decision from replacing one that already authorized direct or indirect dependent work. Changed evidence SHALL still block further dependent work.

#### Scenario: Reject a gate after its dependent has started

- **WHEN** an operator tries to reject a gate that already authorized a dependent attempt
- **THEN** the runner refuses the transition and preserves the original approval and dependent history.

### Requirement: Release decision revision binding

Final approval SHALL cover the exact integrated commit and its quality evidence, together with the verified release candidate and notes. The runner SHALL check that evidence during inspection, decision recording, and final completion.

#### Scenario: Change the checkout during release approval

- **WHEN** the clean integrated checkout or its quality evidence changes after release verification or after approval
- **THEN** the runner blocks a new release decision or run completion until the required evidence is valid and the applicable approvals are current.

### Requirement: Approval receipt consistency

An approval SHALL authorize work only when SQLite records an effective decision and all required receipts match it. The runner SHALL support explicit reconciliation of pending publication. Reconciliation SHALL preserve conflicting files and SHALL NOT start a stage.

#### Scenario: Approval receipt publication is interrupted

- **WHEN** receipt publication or final decision commit is interrupted
- **THEN** dependent work stays blocked. The operator can finish the pending decision against the same valid review and matching receipt data. A receipt on disk alone cannot allow work to proceed.

### Requirement: Adapter timeout validation

The runner SHALL reject a timeout outside the selected adapter's supported range before creating an agent attempt. The stage SHALL stay eligible for an explicit advance with a valid timeout.

#### Scenario: Correct an out-of-range OpenCode timeout

- **WHEN** an operator supplies a timeout above OpenCode's limit and then advances with a supported value
- **THEN** the first call saves no attempt and launches no process. The second call can start the eligible stage once.

### Requirement: Agent report contract

Requests for machine-readable evidence SHALL give the agent the required format, output location, report identity, and integrated revision. Report validation SHALL use the same contract.

#### Scenario: Request a revision-bound check report

- **WHEN** the runner dispatches QA or an applicable review
- **THEN** the request states how to write the required JSON report with its artifact, stage, and attempt IDs, the exact revision, and a boolean result.

### Requirement: Consistent execution outcomes

The runner SHALL validate adapter results and the compatibility of execution evidence with stage status before writing or relying on a saved outcome. If the adapter reports success but completion evidence fails verification, the runner SHALL record the distinct completion failure. A malformed adapter result SHALL leave the attempt unresolved.

#### Scenario: Reopen contradictory outcome evidence

- **WHEN** a saved successful stage claims a failed or timed-out adapter result
- **THEN** the run store rejects the contradictory state before any dispatch.

### Requirement: Transitive integrated checkout verification

Each operation that relies directly or indirectly on the integrated revision SHALL verify the clean candidate checkout. Checkout drift SHALL block the operation until restored. Observed changes to durable evidence SHALL still invalidate the relevant gate or approval.

#### Scenario: Restore the candidate checkout

- **WHEN** an indirect dependent was blocked by checkout drift alone and the clean integrated commit is restored
- **THEN** the existing evidence can authorize a subsequent explicit operation.

### Requirement: Typed check results

A deterministic handler SHALL return a typed result with a boolean decision, text diagnostics, and correctly typed evidence claims for declared outputs. Malformed results SHALL NOT be recorded as trusted passes.

#### Scenario: Return a truthy value instead of a boolean

- **WHEN** a check handler supplies a string as its decision
- **THEN** the runner records no passing result and blocks dependent work.

### Requirement: Persisted agent production evidence

Before relying on a successful agent stage, the runner SHALL verify saved starting and final output evidence against the artifact production rules. A v2 run with insufficient production evidence SHALL remain available for inspection and SHALL NOT authorize further execution or completion.

#### Scenario: Reopen a legacy output without starting evidence

- **WHEN** a successful agent stage has final file digests but lacks the starting snapshot needed to prove production
- **THEN** inspection shows the saved result and advancement is blocked without replay.

### Requirement: Strict approval inputs

The runner SHALL require an actual boolean approval decision and valid nonblank string identities before revalidating evidence or recording a decision.

#### Scenario: Supply a truthy non-boolean approval

- **WHEN** a caller supplies a string for the approval decision
- **THEN** the runner rejects it without changing state or publishing receipts.

### Requirement: Versioned deterministic gate passes

The runner SHALL record a gate evidence format version when it persists a strictly validated deterministic pass. It SHALL use the same format validator when reading, recording, and relying on a saved pass. Legacy unversioned passes SHALL remain inspectable without automatic upgrade and SHALL NOT authorize recovery, dependent execution, approval eligibility, or run completion.

#### Scenario: Reopen a completed legacy pass

- **WHEN** a saved successful deterministic gate contains an unversioned pass
- **THEN** inspection preserves the saved evidence and operations that depend on the pass are blocked.

#### Scenario: Recover after the current pass was saved

- **WHEN** an attempt was interrupted after its current-format pass was saved
- **THEN** supervised recovery can accept it after verifying the attempt and its artifact evidence without replaying the handler.

### Requirement: Scoped independent review report publication

The supervised workflow SHALL allow the code, design, and security reviewers to produce their own findings and result through a structured stage response. Harness SHALL publish only the current stage's declared generated review files at validated project-relative destinations. The OpenCode reviewer configuration SHALL deny edit, shell execution, and delegation. The response SHALL NOT grant access to another destination.

#### Scenario: Publish a current independent review

- **WHEN** a reviewer returns a successful response containing both expected artifacts and a valid result for the current stage, attempt, and integrated revision
- **THEN** Harness SHALL publish the findings and result at the two authorized paths and verify their evidence before completing the stage.

#### Scenario: Reject invalid reviewer output

- **WHEN** a reviewer returns malformed content, an artifact outside its stage, or an incorrect report identity
- **THEN** Harness SHALL publish neither report and SHALL NOT complete the stage.

#### Scenario: Reject a protected output destination

- **WHEN** a review output would overwrite an existing file, alias a protected artifact, or escape the project root
- **THEN** Harness SHALL block publication and SHALL NOT complete the stage.

#### Scenario: Report a failed review or interrupted publication

- **WHEN** the review result is valid but reports failure, or publication fails before both files are verified
- **THEN** the quality gate SHALL NOT pass on that evidence. An incomplete publication SHALL NOT establish stage completion or authorize replay.

### Requirement: Original baseline-to-candidate review evidence

For the updated workflow, the integration check SHALL publish a deterministic comparison of the recorded source baseline and the verified integrated candidate. The comparison SHALL identify both commits and cover added, edited, and deleted files across the full tree difference. Code review SHALL require the comparison and its matching integrated revision. Missing or changed evidence SHALL block dependent work under the existing validation rules.

#### Scenario: Review changes spanning several commits

- **WHEN** the integrated candidate contains multiple commits and a file was deleted before the final commit
- **THEN** the published comparison SHALL include that deletion and the other surviving changes between the baseline and candidate.

#### Scenario: Review a matching baseline and candidate tree

- **WHEN** the baseline and candidate trees match
- **THEN** the check SHALL publish valid evidence that identifies the two commits and records an empty difference.

#### Scenario: Inspect saved plans

- **WHEN** an older run is opened after the workflow is updated
- **THEN** its saved plan and evidence SHALL remain inspectable and SHALL NOT be silently converted to the updated review contract.

### Requirement: Immutable implementation task evidence

The supervised workflow SHALL preserve the planner's bound task evidence for dependent stages. The operator SHALL keep the editable task tracker separate from the bound plan when progress updates would otherwise change that evidence. Progress reconciliation SHALL use verified stage outcomes and SHALL preserve the bound plan.

#### Scenario: Reconcile task progress

- **WHEN** a run closes and the operator reconciles OpenSpec tasks
- **THEN** verified outcomes SHALL determine task completion and the original bound implementation plan SHALL remain unchanged.

### Requirement: Validate the SDLC review handoff at run creation

Every new supervised SDLC plan SHALL include an active Code Review agent (`code-review` with role `code-reviewer`) that depends on the deterministic Integration stage for `code-review-diff` and `integrated-revision`. Integration SHALL be the sole producer of both artifacts and Code Reviewer SHALL require both as effective inputs. This requirement applies at the shared run creation boundary. Generic plans outside the SDLC review contract SHALL retain their existing behavior.

#### Scenario: Reject an incomplete new SDLC plan

- **WHEN** any caller creates a supervised SDLC run with a missing producer or consumer side of the handoff
- **THEN** run creation SHALL fail before persisting the plan, including when the plan was built from a historical definition.

#### Scenario: Load historical SDLC evidence

- **WHEN** an existing revision-only SDLC run is opened
- **THEN** Harness SHALL retain its persisted contract and apply its original evidence rules.

### Requirement: Classify new supervised SDLC plans before validating their contract

Harness SHALL classify new plans before validating the Integration handoff. The shipped workflow SHALL declare the SDLC contract and planning SHALL preserve it. Harness SHALL reject unknown or contradictory declarations before persistence.

#### Scenario: Detect SDLC intent from a reserved marker

- **WHEN** an active or skipped stage uses either Code Reviewer identifier, a reserved code review or quality gate artifact, or a reserved SDLC gate identifier
- **THEN** Harness SHALL recognize SDLC intent regardless of the workflow name or declaration.

#### Scenario: Reject an inconsistent or absent Code Review stage

- **WHEN** a plan classified as SDLC lacks an active canonical Code Review agent or uses either Code Reviewer identifier inconsistently
- **THEN** Harness SHALL reject creation before persistence.

#### Scenario: Reject a conflicting generic declaration

- **WHEN** a plan declares itself generic but retains any reserved SDLC marker
- **THEN** Harness SHALL reject creation before persistence.

#### Scenario: Create a generic orchestration run

- **WHEN** a plan has no SDLC declaration or reserved SDLC marker
- **THEN** Harness SHALL allow creation under the existing generic orchestration rules.
