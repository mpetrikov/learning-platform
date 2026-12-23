# Tasks

Use the [agent-execution delta](specs/agent-execution/spec.md) for acceptance criteria and the [design](design.md) for the adapter and worker boundary.

## 1. Local Herdr control

- [ ] 1.1 Qualify the Herdr 0.9.5 CLI against a disposable local session with a harmless Python fixture. Verify workspace creation with explicit cwd and unchanged focus, returned IDs, a ready-shell process snapshot, and the distinction between dispatch acknowledgment and worker completion. Check both pane and workspace IDs after closing the sole pane and after closing the original pane with an additional tab present. Record the verified commands and response shapes without starting a model.
- [ ] 1.2 Implement request validation, local session selection, and creation and inspection of the owned pane. Test invalid input, missing executable, unavailable server, duplicate or ambiguous ownership, and unexpected process state. Verify that rejected requests send no pane input and that operations use explicit identifiers.

## 2. Single-prompt execution

- [ ] 2.1 Implement the private request and result handoff and the pane worker that delegates to the existing OpenCode adapter. Test atomic publication, request identity, startup outside the harness checkout, exact multiline Unicode and metacharacter delivery, and forwarding role, cwd, and model fields without placing prompt content on the command line or in terminal input.
- [ ] 2.2 Connect the worker result to the common execution contract. Test delayed completion after Herdr acknowledges dispatch, role rejection, malformed or stale result records, exit diagnostics, and omitted metadata. Verify that neither pane IDs nor terminal output establish success or native session metadata.
- [ ] 2.3 Apply the shared monotonic deadline and dispatch failure classification. Test deadline expiry before dispatch, a worker that starts late, late results with valid evidence, and uncertain delivery without retry.
- [ ] 2.4 Verify pane, workspace, and handoff removal within the bounded cleanup allowance before returning `SUCCESS`. Add regression tests for an already-closed pane, a workspace removed with its only pane, a safely closable residual workspace, an unrelated tab, and an unavailable verification or failed cleanup operation. Assert that unconfirmed cleanup converts an otherwise successful attempt to `EXECUTION_FAILURE` while retaining worker evidence, preserves existing non-success statuses with cleanup diagnostics, and leaves unowned resources alone.
- [ ] 2.5 Document a standalone Python example in `harness/README.md`, including the supported local Herdr version and session setup, trust requirements, cleanup behavior, and the supervised execution limit. Verify the example against the adapter API and retain the roadmap prerequisite for bounded output and resource limits.

## 3. Integration verification

- [ ] 3.1 Run the full unit suite and an end-to-end Herdr attempt with a fake OpenCode executable in a disposable local session. Verify that the attempt leaves neither its pane nor workspace behind and preserves a separate baseline workspace. Verify both planning modes launch no agent, validate the OpenSpec change strictly, and mark the Herdr adapter milestone complete in `harness/ROADMAP.md` after verification.
- [ ] 3.2 Document a reproducible milestone 7 smoke test for the local OpenCode–Herdr integration. Record the qualified versions, sanitized configuration prerequisites, offline commands, expected results, and observed results. Distinguish the local integration smoke test from adapter qualification in task 1.1 and link the [foundation review](../archive/2026-12-23-fix-foundational-workflow-contracts/review-astra-foundation.md) for L3.
