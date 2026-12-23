# Astra independent review

**Verdict at the reviewed revision — BLOCKED.** Astra reported five High, six Medium, and two Low findings. This record preserves the findings, evidence, and recommended fixes from the review. All 13 findings were checked again against the code before preparing stages 4–7 in [tasks.md](tasks.md).

## Scope and verification

The review compared [proposal.md](proposal.md), [design.md](design.md), [the delta spec](specs/workflow-orchestration/spec.md), and the eight original tasks against 16 changed files in `f75cc9b..8c8a1b7`.

| Commit | Stage |
| --- | --- |
| `59e26f5` | Persistent execution state |
| `7fac3a1` | Sequential SDLC orchestrator |
| `8c8a1b7` | Runtime human approval gates |

Astra also inspected the index, working tree, untracked files, execution contract, OpenCode adapter, workflow, role definitions, and tests. Focused checks used an in-memory SQLite database, an offline adapter, and controlled artifact or Git evidence. The source locations below refer to the reviewed commit.

## High findings

### H1 — Recovery accepts unverified completion

`resolve_interrupted()` accepts any nonempty evidence mapping and marks the stage successful. In the review check, a comment alone completed an interrupted deterministic gate and released a dependent agent. The recovery path needs to verify declared outputs, saved bindings, and a passing result from a trusted check. A failed recovery must leave the run interrupted. [run_state.py:395](../../../harness/run_state.py#L395), [run_state.py:408](../../../harness/run_state.py#L408)

### H2 — Changed check inputs can leave release eligible

Successful deterministic gates are skipped during approval revalidation. Release checks its own declared inputs, which omit some original review results. In the review check, changing a code review result from passing to failing after the quality gate still allowed release to run. Save and recheck the inputs behind every deterministic result before releasing dependents. [orchestration.py:107](../../../harness/orchestration.py#L107), [orchestration.py:337](../../../harness/orchestration.py#L337), [checks.py:16](../../../harness/checks.py#L16)

### H3 — Clean HEAD can be recorded as the wrong candidate

Integration checks that the checkout is clean. It does not use the saved baseline or prove that the candidate contains the applicable implementation. The review check accepted a different clean commit for a run with no implementation scope. Require the saved baseline for that scope. For implementation runs, verify the candidate against the baseline and applicable implementation evidence. [checks.py:9](../../../harness/checks.py#L9), [orchestration.py:345](../../../harness/orchestration.py#L345)

### H4 — Release approval omits the integrated revision

The final gate reviews the candidate document and release notes. A simulated checkout change after release verification still allowed approval and `run_complete`, with neither action checking HEAD. Bind the decision to the integrated commit and the quality evidence. Recheck both during inspection, approval, and completion. [orchestration.py:246](../../../harness/orchestration.py#L246), [orchestration.py:356](../../../harness/orchestration.py#L356), [sdlc.json:207](../../../harness/workflows/sdlc.json#L207)

### H5 — One report can stand in for independent checks

Mapping validation works one artifact at a time. The quality gate checks the pass flag and revision, leaving report and producer identity unchecked. In the review check, one file satisfied QA, code review, and security review. Reject conflicting report bindings and verify the artifact, stage, attempt, and revision for each report. [__main__.py:116](../../../harness/__main__.py#L116), [checks.py:23](../../../harness/checks.py#L23), [orchestration.py:362](../../../harness/orchestration.py#L362)

## Medium findings

### M1 — Restoring old content can reactivate an approval

Revalidation detects changed evidence while keeping the saved approval successful. The review check showed that restoring the original content allowed the dependent agent to run without a new decision. Record detected invalidation and require a fresh review. [orchestration.py:255](../../../harness/orchestration.py#L255)

### M2 — A later rejection can replace a decision after dependent work

The guard for work that has already started only applies to some approval actions. A rejection replaced the original approval in the review check and left a rejected gate followed by a successful dependent. Enforce decision transitions and keep the original decision in the history. [orchestration.py:209](../../../harness/orchestration.py#L209), [run_state.py:456](../../../harness/run_state.py#L456)

### M3 — The store accepts inconsistent stage history

The store checks individual row fields. The start operation checks that a stage is pending. In the review check, the store allowed a dependent to start and complete while its prerequisite approval was pending. Enforce stage order and prerequisite rules on writes and when reopening state. [run_state.py:274](../../../harness/run_state.py#L274), [run_state.py:428](../../../harness/run_state.py#L428)

### M4 — A file can be counted as newly produced without proof

Success checks that outputs exist and records their current digests. A fake adapter returned success without writing anything, and an old file counted as the new output. Capture output state before execution. Require fresh evidence for generated outputs and define how the workflow can reuse verified originals. [orchestration.py:172](../../../harness/orchestration.py#L172), [artifacts.py:62](../../../harness/artifacts.py#L62)

### M5 — An invalid timeout consumes the attempt

The orchestrator accepts positive finite numbers. OpenCode accepts up to 86,400 seconds. The review check used 86,401 seconds and saved a terminal failure without launching a process. The next advance with a valid timeout was blocked. Check the OpenCode limit before recording an attempt. Keep the generic interface independent of the backend. [orchestration.py:83](../../../harness/orchestration.py#L83), [orchestration.py:144](../../../harness/orchestration.py#L144), [opencode.py:243](../../../harness/opencode.py#L243)

### M6 — Quality evidence publication can overwrite project files

The quality gate writes directly to its mapped path. A valid project-relative binding can point to a source file, an input, or an unrelated report. Check for conflicts, preserve existing content, and publish complete files atomically. [checks.py:37](../../../harness/checks.py#L37), [artifacts.py:33](../../../harness/artifacts.py#L33)

## Low findings

### L1 — A receipt can survive a failed approval commit

The approval command writes receipts before saving the decision. A partial write or SQLite failure can leave a receipt on disk without a matching decision. SQLite remains authoritative. An identical receipt can be reused today, while an incomplete receipt requires manual work. Publish complete receipts atomically and define how to reconcile an interrupted approval. [orchestration.py:228](../../../harness/orchestration.py#L228), [orchestration.py:293](../../../harness/orchestration.py#L293)

### L2 — Agents lack the report contract that the fake adapter uses

The quality gate expects JSON with `passed` and `revision`. The fake adapter already writes that format. The agent prompt passes output paths and leaves the JSON contract out. The agent roles also lack that exact format. Give each affected agent the same artifact contract the gate validates, and test the generated request. [orchestration.py:379](../../../harness/orchestration.py#L379), [test_approvals.py:191](../../../harness/tests/test_approvals.py#L191)

## Review outcome

The review found that backend independence, explicit project selection, project locking, SQLite schema versioning, single-stage advance, and execution-free planning worked as designed. The happy-path offline SDLC test passed. The findings block recovery, evidence checks, or approval enforcement in cases the original suite missed. Astra recommended sharing validation across normal execution, recovery, approval recording, and stored state while keeping the current architecture.

| Original task | Review result |
| --- | --- |
| 1.1 Persistent state | Partial, M3 |
| 1.2 Project lock | Pass |
| 1.3 Interrupted attempts | Blocked, H1 |
| 2.1 Single-stage execution | Partial, M5 |
| 2.2 Artifacts and deterministic gates | Blocked, H2, H3, H5, M4, M6 |
| 2.3 OpenCode entry point | Partial, L2 |
| 3.1 Human approvals | Blocked, H4, M1, M2 |
| 3.2 Offline SDLC | Pass for the tested scenario |

Python 3.12.3 ran all 82 tests successfully. Strict OpenSpec validation, the committed and staged whitespace checks, and the CRLF-aware check passed. The working tree had line-ending differences in `.gitignore`, `AGENTS.md`, `harness/workflows/sdlc.md`, and `opencode.jsonc`. The first three had CRLF endings and the last had mixed endings. The differences disappeared with `git diff --ignore-cr-at-eol`. There were no new untracked files at the reviewed revision. These line-ending differences are outside the findings and the verdict.

The five High findings blocked approval. Stages 4–7 track every finding and its missing regression test before the change can be reviewed again.
