# Tasks

Follow the [design](design.md) and the [orchestration spec](specs/workflow-orchestration/spec.md). Complete and test each group before starting the next.

## 1. Persistent execution state

- [x] 1.1 Save the explicit project root, plan, stage states, and evidence in the versioned local run store. Test initial schema creation, restart, and root mismatch. Verify that missing state on reopen, corrupt state, and unsupported versions block writes and dispatch, preserve existing files, and produce useful diagnostics.
- [x] 1.2 Add the project lock. Test contention from separate processes using different runs and path aliases for the same project. Verify the lock spans external execution and the final state commit, releases on process exit, and allows work in another project.
- [x] 1.3 Add create, inspect, and interrupted-attempt resolution operations. Test a crash between recording an attempt and saving its outcome. Verify that all runs in the project stay blocked until an operator resolves the interrupted attempt. Verify that inspection and resolution never dispatch work. Document project selection and recovery.

## 2. Sequential SDLC orchestrator

- [x] 2.1 Add a one-stage operation with a structured outcome and call it once per explicit advance. Use the saved plan and an injected execution adapter. Test that a newly ready stage waits for the next advance and that failures, timeouts, or interruptions block dispatch. Keep approval stages blocked until group 3.
- [x] 2.2 Resolve originals through the project-supplied artifact mapping and add explicit deterministic check handlers. Test the same workflow in two projects with different bindings. Test saved bindings, missing or changed inputs, path and symlink escapes, missing outputs after agent success, and review against the integrated revision. Verify a missing or failed check never releases dependent stages.
- [x] 2.3 Connect the operator entry point to OpenCode and document supervised use. Test the entry point with a fake adapter and verify both existing plan modes remain execution-free.

## 3. Runtime human approval gates

- [x] 3.1 Add inspection and explicit approve or reject actions. Test that pending, rejected, and stale approvals block dispatch, valid approvals survive restart, and a decision makes no agent call. Document the operator flow.
- [x] 3.2 Test a complete supervised run with an offline adapter, including interruption, recovery without replay, a human gate, and an original artifact handoff. Run the full unit suite and strict OpenSpec validation.
