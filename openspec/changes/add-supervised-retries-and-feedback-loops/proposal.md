# Proposal

## Why

The Todo E2E recorded a successful Code Review execution with two blocking findings and a failed Quality Gate. The current supervised lifecycle blocks Release and has no way to retry a technical failure or return verified product findings to Implementation.

## What Changes

- Add one current versioned SQLite schema at the canonical project path. Derive execution authority from a fixed saved plan and ordered typed lifecycle records.
- Admit and reload supervised SDLC plans only after validating scope, roles, producers, approvals, controlled reviews, deterministic checks, and required ordering. Reject generic plans that use reserved SDLC authority and verify the active candidate independently at release boundaries.
- Allow one operator-authorized technical retry per stage per iteration, up to eight per run, only when trusted evidence shows that repeating the operation is safe. Make project holds independent of attempt outcomes and run status.
- Allow up to two operator-authorized remediation iterations from a typed negative Quality Gate. Deliver all original actionable feedback and require a new owned candidate delta and a complete set of current checks.
- Anchor the first implementation writer to the approved original baseline and verify each later writer's clean operator commit boundary.
- Protect originals and control state from the worker. Activate only outputs from attributable execution with complete trusted production evidence. Keep one explicit advance per stage and preserve the reviewer role boundary.
- **BREAKING** Replace the current execution state and evidence contracts. An unsupported database version blocks access without creating or changing the database or its recovery files. The recorded Todo run is historical evidence. A future Real-provider E2E starts from a fresh project run with new approvals and outputs.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `workflow-orchestration` covers state authority, effect checks, trusted recovery, immutable evidence, and retries and remediation.
- `workflow-planning` covers the fixed current SDLC plan contract, authorized routes, and persisted limits.

## Impact

The change affects the planner, run store, sequential runner, OpenCode execution observations, worker boundary, artifact publication, deterministic gates, operator CLI, and offline tests. The worker boundary requires architecture approval and verification in the target WSL environment before live execution.

The first version covers implementation defects within approved scope. Human Feedback and F-E2E-01 stay deferred. Integration ownership is enforced in the plan for F-E2E-02. General planner prose validation remains separate. Trusted bindings and an original artifact index address F-E2E-03. Herdr execution, parallelism, worktrees, automatic model escalation, and application changes are outside scope.

This revision is for independent architecture follow-up. The current Todo database and artifacts are retained as recorded evidence.
