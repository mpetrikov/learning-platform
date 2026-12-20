# Proposal

## Why

The harness can plan for Herdr, but callers can currently execute a single prompt only through the direct OpenCode adapter. The next [roadmap milestone](../../../harness/ROADMAP.md) needs an interchangeable adapter for supervised execution in Herdr.

## What Changes

- Add a Herdr adapter that accepts the existing `ExecutionRequest` and returns the existing `ExecutionResult` through `ExecutionAdapter`.
- Run one prompt in a dedicated pane on a trusted local Herdr session. Use OpenCode as the initial worker so the existing project roles, model overrides, permissions, and response handling apply in both execution modes.
- Use a structured result associated with the request to report completion, diagnostics, and available attempt metadata. Apply one caller deadline and report uncertain execution explicitly when dispatch or timeout prevents confirmation.
- Keep planning execution-free. Scheduling, persistent execution state, worktree management, and unattended or concurrent execution belong to later work. Bounded output handling and resource limits remain prerequisites for unattended or concurrent use.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `agent-execution` gains requirements for supervised Herdr dispatch, result evidence, deadline handling, and cleanup under the existing single-prompt contract.

## Impact

Adds an importable Python 3.12 adapter, a private run handoff, offline tests, and usage documentation under `harness/`. The initial target is local WSL2 with Herdr 0.9.5 and the qualified OpenCode runner. The caller selects the adapter without changing request or result types.
