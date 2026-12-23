# Proposal

## Why

The [foundation review](review-astra-foundation.md) found that the OpenCode reviewers cannot produce the files required by the supervised workflow. It also identified gaps in original artifact handoffs and in operator guidance.

## What Changes

- Stage 1 (H1): Keep reviewer tools read-only. Let reviewers submit findings and a result through their current stage response. Harness validates and publishes only that reviewer's two mapped outputs.
- Stage 2 (M1, M2): Give code review deterministic evidence for the full baseline-to-candidate diff. Include the original design system when planning UI work.
- Stage 3 (M3, L1, L2): Define the immutable implementation task plan, progress reconciliation, repeatable setup, authentication, and current model routing.
- Stage 4 (M4): Enforce the authoritative diff handoff when creating new supervised SDLC runs while preserving saved contracts.
- Stage 5 (M4): Make SDLC classification fail closed at run creation, including when Code Review is renamed, re-roled, or missing.
- Track L3 in [the existing Herdr adapter change](../add-herdr-execution-adapter/tasks.md).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `workflow-orchestration`: Publish independent reviewer reports under the existing evidence rules. Provide an authoritative change comparison and preserve the implementation plan as run evidence.
- `workflow-planning`: Require the original design system for UI planning.

## Impact

The implementation affects the reviewer prompts and report publication boundary, the workflow DAG, the integration check, and operator documentation. New run mappings need one additional file binding for code review evidence. The shared adapter request and result types remain unchanged. The approved architecture and current execution guarantees remain in force. The archived change stays closed. Dynamic routing, retries, feedback loops, Herdr execution, parallel execution, and worktree isolation are outside scope.
