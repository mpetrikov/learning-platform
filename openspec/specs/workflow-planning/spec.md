# workflow-planning Specification

## Purpose
The workflow planner turns the scope of a change into an SDLC execution plan. The plan identifies applicable stages, required artifact handoffs, human approvals, and which stages can run together in each execution mode.

## Requirements

### Requirement: Scope-aware SDLC planning

The harness SHALL produce a local plan from a machine-readable SDLC DAG using explicit frontend, backend, UI design, and security-sensitive scope flags. The plan SHALL identify the ordered stages, execution groups, skipped stages with reasons, and applicable human approvals.

#### Scenario: Plan an applicable UI change

- **WHEN** UI design is in scope
- **THEN** the plan schedules UX/UI design and its approval, frontend implementation using the original UI artifacts, and design review of the integrated implementation.

#### Scenario: Plan a backend change

- **WHEN** only backend work is in scope
- **THEN** the plan schedules backend implementation and skips frontend implementation, UI design, its approval, design review, and security review with scope reasons.

### Requirement: Approval prerequisites for design and planning

In both modes, the harness SHALL schedule UX/UI design and architecture after requirements approval and schedule planning after architecture approval and any applicable UX/UI approval. An agent stage SHALL be in a later group than every approval it depends on. Herdr SHALL allow UX/UI design and architecture to share a group when both are ready and their artifact dependencies allow it.

#### Scenario: Plan UI work with an architecture dependency on UI artifacts

- **WHEN** UI design applies and architecture requires the original UI artifacts
- **THEN** requirements approval precedes UX/UI design, architecture follows delivery of the UI artifacts, and planning follows both UX/UI and architecture approvals.

#### Scenario: Plan work without an applicable UX/UI approval

- **WHEN** UI design is outside the scope
- **THEN** architecture follows requirements approval and planning follows architecture approval with the UX/UI approval skipped.

### Requirement: Integrated verification and release gates

The harness SHALL schedule implementation after applicable requirements, UX, and architecture approvals. Testing and applicable reviews SHALL require the same integrated revision after all applicable implementation stages. The plan SHALL require successful quality gate evidence before release verification and require human approval of the verified release candidate.

#### Scenario: Plan security-sensitive full-stack work

- **WHEN** both implementation scopes and security-sensitive work apply
- **THEN** testing, code review, and security review depend on a revision that includes both implementations, and their results are required by the quality gate before release verification.

### Requirement: Execution mode constraints

The harness SHALL plan one active stage per group in OpenCode mode. Herdr mode SHALL group independent, non-conflicting stages and limit each group to at most one source-modifying stage until worktree isolation is implemented. The plan command SHALL only compute and display the plan.

#### Scenario: Compare sequential and parallel plans

- **WHEN** the same scope is planned in both modes
- **THEN** both plans contain the same applicable stages and approval gates, and Herdr can group independent reviews without grouping source-modifying stages together.

### Requirement: Workflow definition validation

The harness SHALL reject duplicate stage identifiers, unresolved dependency or role references, dependency cycles, invalid execution modes, and conditional dependency or artifact handoffs that would leave an applicable stage without a required input.

#### Scenario: Encounter an inapplicable hard prerequisite

- **WHEN** the workflow contains an applicable stage with a mandatory dependency that can be skipped
- **THEN** the planner rejects the workflow and identifies the affected stages.

### Requirement: Original design system input for UI planning

The workflow SHALL give the planner the original design system binding when UX/UI design is in scope. The planner SHALL use the same original binding used by the designer and frontend developer.

#### Scenario: Plan work with UI design

- **WHEN** UX/UI design applies
- **THEN** planning SHALL require the design system together with the original UI specification, flows, and mockups.

#### Scenario: Plan work without UI design

- **WHEN** UX/UI design is outside scope
- **THEN** planning SHALL proceed without requiring a design system binding.
