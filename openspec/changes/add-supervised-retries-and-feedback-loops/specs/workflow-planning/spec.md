# Workflow planning delta

## ADDED Requirements

### Requirement: Current supervised SDLC plan contract

The planner SHALL save effective scope, exact stage and role identities, stage kinds, source-write scopes, producers, approval and artifact edges, controlled review contracts, and deterministic check identities in the current supervised SDLC plan. Reserved SDLC markers SHALL exclude generic classification. The applicable graph SHALL require all relevant checks before Release and require final human approval.

#### Scenario: Plan UI and security verification

- **WHEN** UI and security apply
- **THEN** Frontend is active, the plan carries original UX evidence and approval, Design and Security Review use controlled publication, and both are required before Release.

#### Scenario: Validate a direct plan with an early or weakened Release path

- **WHEN** a plan places Release before required reviews or Testing, substitutes a check, uses duplicate producers, or clears a reviewer's output contract
- **THEN** the plan cannot be admitted even if its artifact bindings are valid.

### Requirement: Fixed versioned lifecycle policy

The supervised SDLC plan SHALL bind the current policy version, allow only scoped feedback routes, and require applicable rechecks. It SHALL record one technical retry per stage per iteration, eight per run, and two remediation iterations. New defaults SHALL NOT alter a saved valid current policy or restore allowances.

#### Scenario: Plan Backend remediation

- **WHEN** the effective scope includes Backend
- **THEN** a permitted Backend route requires a typed negative Quality Gate and verified original feedback and ownership. Integration and all applicable verification stages remain mandatory for the new candidate.

#### Scenario: Route a report outside the applicable scope

- **WHEN** the policy targets a reviewer, a skipped or absent writer, or another stage without approved ownership, or omits a required recheck
- **THEN** the plan is rejected before persistence or dispatch.

#### Scenario: Use an unsupported policy or altered limits

- **WHEN** the contract declares an unsupported version or a Boolean, negative, overflowing or otherwise unsupported limit
- **THEN** the runner rejects it before granting authority. A read-only plan preview starts no work.

### Requirement: Exclusive implementation ownership

A supervised SDLC plan SHALL bind the approved original source baseline and unambiguous source and test ownership, including permitted operations, for every applicable writer. It SHALL require a clean commit boundary between writers. The plan SHALL preserve Integration ownership of the authoritative diff and leave the forward dependencies acyclic.

#### Scenario: Full-stack ownership overlaps

- **WHEN** two writers claim the same relevant source paths without a supported exclusive owner
- **THEN** the plan cannot grant remediation authority for those paths.

#### Scenario: No applicable writer

- **WHEN** the effective scope includes no implementation stage
- **THEN** the plan supplies no product remediation route and Integration requires the original baseline.
