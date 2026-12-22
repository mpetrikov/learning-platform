# Spec Delta

## Purpose

Run a planned SDLC workflow one stage at a time under operator control. Keep progress and decisions available after an interruption.

## ADDED Requirements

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

### Requirement: Supervised sequential execution

Each explicit advance SHALL execute at most one eligible stage in the saved plan order and return its outcome to the caller. Dependencies SHALL be complete before execution. The runner SHALL use the common execution contract for agent stages. Failed or timed-out stages SHALL block progression. Previewing a plan SHALL remain free of execution side effects.

#### Scenario: Advance a ready agent stage

- **WHEN** an operator advances a run whose next agent stage has satisfied dependencies
- **THEN** the runner calls the selected adapter once with the stage role and project root, records the outcome, and returns control to the operator.

#### Scenario: Another stage becomes eligible

- **WHEN** the stage completes and a dependent stage is ready
- **THEN** the current advance returns and the dependent stage waits for a new explicit advance.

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

### Requirement: Runtime human approval

An approval gate SHALL wait for an explicit human decision. The runner SHALL save the decision, operator identity, time, and the exact evidence reviewed. Rejection or changed evidence SHALL block dependent stages. Recording a decision SHALL NOT start another stage.

#### Scenario: Wait for a decision

- **WHEN** the next ready stage is an approval gate
- **THEN** the runner shows the evidence to review and makes no agent call.

#### Scenario: Approve and then change the evidence

- **WHEN** an approved artifact changes before a dependent stage starts
- **THEN** the approval cannot satisfy that dependency and the runner blocks dispatch.
