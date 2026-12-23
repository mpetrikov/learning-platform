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

## Review remediation

Stages 4–7 need approval before implementation. The [Astra report](review-astra.md) records the original findings. Each task includes a regression test that exercises the failing case and checks the corrected behavior. Run the tests without real agent or provider calls. Complete and verify each stage before starting the next.

## 4. Recovery & State Consistency

- [x] 4.1 **H1** — Validate recovery against the saved attempt, input snapshot, artifact bindings, and required output evidence. Reuse normal completion checks. Verify a trusted pass when recovering a deterministic gate. Test comment-only, missing, malformed, stale, and mismatched evidence. Assert that invalid evidence keeps every run for the project blocked and that valid recovery keeps the original attempt ID without replay.
- [x] 4.2 **M3** — Enforce saved plan order, dependencies, stage status, and attempt and decision history at the store boundary and on reopen. Introduce state format version 2 with clear diagnostics for older state. Test early starts, execution after a terminal outcome, contradictory saved history, valid restart, and unchanged version 1 files after rejection.

## 5. Artifact Provenance & Deterministic Gates

- [x] 5.1 **H2** — Save and revalidate the exact evidence behind each deterministic result for direct and indirect dependents and at completion. Test removed or changed QA, code, design, and security reports after a passing quality gate, including reports that release does not list. Assert that stale evidence blocks release and that restoration alone leaves the gate stale.
- [x] 5.2 **H3** — Verify the clean candidate against the baseline and the committed evidence of each applicable implementation. Test baseline-only success, a different clean checkout without implementation scope, an unrelated commit, and a descendant missing one implementation's outputs. Verify successful integration when both implementation scopes are present and pass the same commit to QA and review.
- [x] 5.3 **H5** — Require distinct report bindings and validate report producer and attempt identity against saved evidence. Test identical paths, symlink and hard-link aliases, the wrong producer or attempt, and valid independent reports for one commit.
- [x] 5.4 **M4** — Record output state before dispatch and verify attempt provenance at normal completion and recovery. Test a successful adapter that leaves a pre-existing report untouched, a new valid report, and verified reuse of an original where the artifact contract allows it.
- [x] 5.5 **M6** — Protect existing files and use atomic publication for harness-generated output. Test output mapped to an input or unrelated existing file, and an interrupted publication. Assert that existing bytes are preserved, no partial final file is visible, and dependent work stays blocked.

## 6. Approval Lifecycle & Release Integrity

- [x] 6.1 **H4** — Bind release review and approval to the verified candidate commit and quality evidence. Test checkout or quality evidence drift during inspection, before recording approval, and after approval before run completion. Verify that the stable candidate still completes.
- [x] 6.2 **M1** — Record observed approval invalidation under the project lock. Test changed evidence, restart, and restoration of the original bytes. Assert that the dependent still waits for a fresh decision and that explicit approval of valid evidence can release eligible work.
- [x] 6.3 **M2** — Enforce decision transitions and preserve the decision history. Test that a later rejection or replacement after direct or indirect dependent work starts leaves the original decision intact. Verify that a permitted fresh decision before dependent work preserves the previous record.
- [x] 6.4 **L1** — Reconcile approval receipts from authoritative SQLite state using the shared publication helper. Test interruption during publication and failure of the final SQLite commit after receipts exist. Verify that pending state cannot release work, explicit reconciliation can finish a valid decision, and conflicting receipts are preserved.

## 7. Operator & Agent Contracts

- [x] 7.1 **M5** — Validate OpenCode-specific timeout bounds before persisting an agent attempt. Test 86,401 seconds and then a supported value on the same saved run. Assert that the first call saves no attempt and starts no process, and the second dispatches once. Check the adapter boundary without adding OpenCode limits to other backends.
- [x] 7.2 **L2** — Pass the shared JSON evidence contract to QA and review agents. Test the actual generated request for the output path, report and attempt identity, revision, and boolean result. Verify that reports following the supplied contract pass validation.

After stages 4–7, run the complete offline unit suite, strict OpenSpec validation, and Git diff checks. Request an independent follow-up review while the change is active.

## 8. Execution Invariant Hardening

The [independent follow-up review](review-astra-followup.md) records the findings on revision `1291a1e`.

- [x] 8.1 **F1** — Enforce execution outcome consistency at mutation and persisted-state boundaries. Test malformed adapter results, conflicting stage and adapter statuses, and successful execution with rejected completion evidence.
- [x] 8.2 **F2** — Verify the integrated revision transitively before dependent work, recovery, approvals, and completion. Test dirty and different checkouts, restoration, and permanent artifact invalidation.
- [x] 8.3 **F3** — Strictly validate deterministic handler results and their declared evidence before recording a trusted pass. Test truthy non-booleans, malformed fields, and unexpected or mismatched output claims.
- [x] 8.4 **F4** — Validate persisted agent artifact production evidence before authorizing further work. Test missing and contradictory starting snapshots, generated files, and reused originals, including inspection of older v2 records.
- [x] 8.5 **F5** — Strictly validate approval inputs before inspecting mutable evidence or recording a decision. Test malformed decisions and identities and verify that invalid input leaves state and receipts untouched.

Verification passed for all 123 offline tests, strict OpenSpec validation, and the CRLF-aware Git diff checks.

## 9. Gate Evidence Compatibility

The [third Astra review](review-astra-stage8.md) reproduced F6 on revision `dd1ccb3`.

- [x] 9.1 **F6** — Version strictly validated deterministic gate passes within SQLite v2. Preserve older passes for inspection and block their use for recovery, dependent execution, approval eligibility, and completion.
- [x] 9.2 **F6** — Add cross-version regressions for completed and interrupted passes and positive coverage for execution and recovery under the new contract.
- [x] 9.3 Verify the complete offline suite, strict OpenSpec validation, and Git diffs. Update the roadmap.

All 127 offline tests and strict OpenSpec validation passed. Cross-version probes using saved state from revision `1291a1e` confirmed that completed and interrupted legacy passes remain inspectable and cannot authorize work. Git diff checks passed.
