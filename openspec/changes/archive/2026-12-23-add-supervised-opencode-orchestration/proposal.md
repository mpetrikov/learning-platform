# Proposal

## Why

The harness can plan an SDLC workflow and run one OpenCode prompt. Operators need a way to execute the plan one stage at a time, keep progress on disk, and make approval decisions.

## What Changes

- Bind each run to one explicit project root and save its plan, stage state, and evidence.
- Add supervised sequential execution through the existing execution contract. Use OpenCode as the first adapter.
- Recover interrupted runs for inspection. Keep incomplete attempts blocked until an operator resolves them with evidence or stops the run.
- Pass references to original project artifacts and enforce human approval gates during execution.
- Address the 13 findings in the [Astra review](review-astra.md) within supervised OpenCode orchestration. The [design](design.md) and [tasks](tasks.md) describe the planned corrections and regression checks.
- Defer Herdr integration, parallel execution, automatic retries, feedback loops, autonomous execution, and the resource limits planned for unattended execution.

## Capabilities

### New Capabilities

- `workflow-orchestration`: Supervised execution, durable run state, and runtime approvals for a planned workflow.

### Modified Capabilities

None.

## Impact

Adds a run store and a supervised runner to the harness. The existing planner and single-prompt adapter contract provide the inputs and execution boundary.
