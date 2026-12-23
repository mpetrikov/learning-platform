# Independent follow-up review — BLOCKED

**Change** `add-supervised-opencode-orchestration`  
**Baseline** `8c8a1b7` · **Reviewed revision** `1291a1e`  
**Scope** Stages 4–7, including implementation, architecture, regression tests, and updated OpenSpec artifacts.

The remediation substantially improves the original implementation. All 114 tests pass, and strict OpenSpec validation succeeds. However, additional offline checks exposed execution and evidence-validation gaps that prevent approval.

| Result | Count |
|---|---:|
| RESOLVED | 9 |
| PARTIALLY RESOLVED | 4 |
| UNRESOLVED | 0 |
| New findings | 5 |

## 1. Original Astra findings

Baseline: [review-astra.md](//wsl.localhost/Ubuntu-24.04/home/max/projects/learning-platform/openspec/changes/add-supervised-opencode-orchestration/review-astra.md)

### High severity

| ID | Status | Review assessment |
|---|---|---|
| H1 | **PARTIALLY RESOLVED** | Recovery verifies attempt identity, saved inputs, outputs, provenance, and a persisted gate pass. Comment-only recovery is rejected. A malformed positive-looking handler result can still establish a trusted pass. See F3. |
| H2 | **PARTIALLY RESOLVED** | Changed or missing reports invalidate deterministic gates persistently. Indirect dependents and completion can still bypass checkout verification when they do not explicitly consume the revision. See F2. |
| H3 | **RESOLVED** | Integration verifies the baseline, commit ancestry, declared source changes, committed test files, and recorded content digests. |
| H4 | **RESOLVED** | Release approval includes the integrated revision and quality evidence. Inspection, decision recording, and final completion reject checkout and quality drift in the built-in workflow. |
| H5 | **RESOLVED** | Independent reports require distinct paths and file identities, including symlink and hard-link detection. Producer, artifact, attempt, revision, and boolean result are validated. |

### Medium severity

| ID | Status | Review assessment |
|---|---|---|
| M1 | **RESOLVED** | Observed approval invalidation persists across restart and restoration. A fresh decision is required. |
| M2 | **RESOLVED** | Replacement and rejection are prevented after dependent work begins. Permitted earlier replacements preserve decision history. |
| M3 | **PARTIALLY RESOLVED** | Stage ordering, prerequisites, terminal progression, and attempt uniqueness are enforced. Contradictory execution outcomes are still accepted at the store boundary and on reopen. See F1. |
| M4 | **PARTIALLY RESOLVED** | Normal execution and recovery enforce output freshness and explicit original reuse. Previously successful agent records without adequate provenance can still authorize subsequent work. See F4. |
| M5 | **RESOLVED** | OpenCode timeout bounds are checked before recording an attempt. A subsequent valid advance remains possible. Other adapters retain independent limits. |
| M6 | **RESOLVED** | Harness-generated files use shared atomic publication, conflict detection, existing-content preservation, and post-publication verification. |

### Low severity

| ID | Status | Review assessment |
|---|---|---|
| L1 | **RESOLVED** | SQLite records pending approval publication before receipts become effective. Interrupted publication and failed final commits support explicit reconciliation. |
| L2 | **RESOLVED** | QA and review prompts include the shared JSON template, output location, identity fields, integrated revision, and boolean result instructions. |

### Regression-test coverage inspected

All references below are relative to `harness/tests/`.

| Findings | Regression tests |
|---|---|
| H1 | `test_orchestration.py:142–243`, `test_run_state.py:291–330` |
| H2 | `test_gate_provenance.py:313–372` |
| H3 | `test_gate_provenance.py:94–151` |
| H4 | `test_gate_provenance.py:199–255` |
| H5 | `test_gate_provenance.py:257–311` |
| M1–M2 | `test_approvals.py:91–184` |
| M3 | `test_run_state.py:181–230` |
| M4 | `test_gate_provenance.py:374–449` |
| M5 | `test_orchestration.py:100–130` |
| M6 | `test_gate_provenance.py:451–500` |
| L1 | `test_approvals.py:186–283` |
| L2 | `test_approvals.py:294–422` |

The existing regression tests exercise the original failing scenarios effectively. The remaining issues concern additional cases outside those tests.

## 2. New findings

### F1 — HIGH · Contradictory execution outcomes can authorize dependent work

**Locations**

- `harness/run_state.py:563–596`
- `harness/run_state.py:886–909`

**Reproduction — confirmed using in-memory SQLite**

1. Start an agent stage through `RunExecution.start()`.
2. Call `finish()` with `StageStatus.SUCCEEDED` and execution evidence containing `ExecutionStatus.TIMEOUT`.
3. Reopen the saved state.
4. Advance the dependent stage.

The store accepts the contradictory record, and the dependent executes successfully.

The normal orchestrator correctly translates execution statuses. The public store API and persisted-state validator do not enforce the same invariant.

**Recommended fix**

Centralize outcome validation and invoke it before committing transitions and while reopening state. Reject successful agent records containing unsuccessful execution results. Preserve the legitimate case where an adapter succeeds but subsequent artifact verification fails.

Add regression tests for contradictory timeout, execution failure, and invalid-response records.

---

### F2 — HIGH · Transitive gate verification skips checkout consistency

**Locations**

- `harness/run_state.py:326–364`
- `harness/stage_evidence.py:186–199`
- `harness/orchestration.py:105–110`

The deterministic gate revalidation path explicitly passes `check_checkout=False`.

**Reproduction — confirmed using controlled Git evidence**

1. Complete integration at revision A.
2. Complete a direct dependent consuming `integrated-revision`.
3. Simulate a checkout change to revision B.
4. Advance an indirect dependent that does not directly list `integrated-revision`.
5. Request run completion.

Observed results:

| Operation | Result |
|---|---|
| Indirect dependent | `COMPLETED` |
| Final advance | `RUN_COMPLETE` |
| Checkout verification calls during those operations | 0 |

The current built-in release workflow has additional explicit revision checks, which protect its tested path. The generic execution invariant remains incomplete.

**Recommended fix**

Verify applicable integrated revisions transitively during dependent eligibility and completion. Keep temporary checkout drift distinct from permanent artifact invalidation so restoring the correct checkout retains the intended existing behavior.

---

### F3 — HIGH · Malformed deterministic check results can establish a trusted pass

**Locations**

- `harness/orchestration.py:144–149`
- `harness/orchestration.py:178–180`
- `harness/run_state.py:870–884`

The orchestrator relies on the truthiness of `result.passed`. Python type annotations do not enforce a boolean at runtime.

**Reproduction — confirmed using an offline injected handler**

A handler returns:

```python
CheckResult(passed="false")
```

The gate completes successfully and releases its dependent.

I also simulated interruption after the trusted gate pass was persisted. Recovery accepted that pass and subsequently authorized the dependent.

The built-in handlers return actual booleans. This issue affects the configurable handler boundary and future integrations.

**Recommended fix**

Validate the handler result before recording any pass. Require `type(result.passed) is bool` and accept only explicit `True` as success. Reject malformed result structures without creating trusted completion evidence.

Test both normal execution and interrupted recovery.

---

### F4 — HIGH · Existing v2 agent records can bypass production evidence

**Locations**

- `harness/run_state.py:575–596`
- `harness/stage_evidence.py:26–46`
- `harness/stage_evidence.py:202–225`

Starting output evidence is optional during persisted-state validation. Previously successful agent outputs are subsequently consumed without verifying their original production evidence.

**Reproduction — confirmed using in-memory SQLite**

1. Construct a successful agent record matching the earlier Stage 4 v2 format, without `starting_outputs`.
2. Supply valid current file digests.
3. Reopen the state and advance a dependent.

The dependent executes.

I also checked the built-in requirements workflow with identical starting and final generated-output digests. The runner returned `WAITING_APPROVAL`, even though normal completion would reject those outputs as unchanged.

The existing regression at `test_gate_provenance.py:359` covers missing starting evidence for deterministic gates. Equivalent protection is missing for successful agent records.

**Recommended fix**

Validate persisted agent production evidence before permitting downstream use. Preserve older v2 records for inspection, while blocking progression when required production evidence cannot be established.

Add tests covering missing starting snapshots, unchanged generated outputs, and explicitly permitted original reuse.

---

### F5 — MEDIUM · Malformed approval input can become an approval

**Locations**

- `harness/orchestration.py:204–210`
- `harness/run_state.py:806–843`
- `harness/run_state.py:865–868`

**Reproduction — confirmed using in-memory SQLite**

Calling the Python approval API with:

```python
approved="false"
```

records an effective `approve` decision and permits dependent execution.

The CLI supplies a real boolean, so its existing approve and reject commands are unaffected. The public Python API remains vulnerable to incorrectly decoded operator input.

**Recommended fix**

Require an actual boolean at the authoritative approval-recording boundary before publishing receipts or changing state. Add tests for strings, numbers, `None`, and other invalid values.

## 3. Architecture assessment

### Execution invariants

| Invariant | Assessment |
|---|---|
| Sequential execution and explicit advance | PASS |
| Project-level locking | PASS |
| Interrupted attempt blocks other runs | PASS |
| Recovery without replay | PASS for valid handler contracts |
| Approval invalidation and history | PASS |
| Deterministic evidence revalidation | PARTIAL |
| Persisted execution-outcome consistency | PARTIAL |
| Artifact production provenance | PARTIAL |
| Built-in release revision binding | PASS |
| Atomic harness publication | PASS |

### SQLite v2 compatibility

The versioning implementation is substantially improved.

- Schema version 2 is explicit.
- New databases initialize their schema and version transactionally.
- Existing databases receive a read-only version check before writable access.
- Schema, SQLite integrity, foreign keys, project identity, and stage ordering are checked.
- Version 1 rejection and preservation of existing database and journal bytes are covered by passing tests.

**Assessment:** Version 1 rejection passes the exercised scenarios. Version 2 semantic compatibility remains incomplete because of F1 and F4.

The important remaining distinction is between a structurally valid database and execution history that actually proves its recorded outcomes.

### Module boundaries

The separation into `artifacts.py`, `stage_evidence.py`, `approval_evidence.py`, and `checks.py` improves maintainability and makes validation easier to reuse.

One architectural concern remains. `run_state.py` now contains 925 lines and combines storage, locking, schema validation, transition policy, approval lifecycle, recovery, and gate verification. Its local imports also reflect circular dependencies between state and evidence modules.

I recommend consolidating shared execution invariants into dedicated validation functions as part of the corrective work. A broader architectural redesign is unnecessary for this milestone.

### Backend independence and Herdr readiness

**PASS at the architecture boundary.**

- `ExecutionAdapter` remains backend-neutral.
- OpenCode-specific timeout limits remain within its adapter.
- Optional `AdapterTimeoutValidation` supports other backend policies.
- Report contracts remain provider-independent.
- Planning remains execution-free in both modes.
- Injected adapters remain compatible with the proposed synchronous Herdr execution model.

F3 should be corrected before extending the number of trusted execution boundaries.

Herdr runtime integration was outside this review. No Herdr session or worker was started.

## 4. Verification results

| Check | Result |
|---|---|
| Complete Python unit suite | **PASS — 114/114** |
| Python version | 3.12.3 |
| Suite duration | 24.468 seconds |
| Strict validation of reviewed change | **PASS** |
| Strict validation of all OpenSpec items | **PASS — 4/4** |
| OpenSpec task completion | 21/21 |
| Git whitespace check, `8c8a1b7..HEAD` | **PASS** |
| Git whitespace check, `f75cc9b..HEAD` | **PASS** |
| Git whitespace check, `92cb06c..HEAD` | **PASS** |
| Staged Git diff check | **PASS** |
| CRLF-aware working-tree check | **PASS** |
| Additional independent invariant probes | **FAIL — findings above** |

The following pre-existing line-ending differences were confirmed and excluded:

- `.gitignore`
- `AGENTS.md`
- `harness/workflows/sdlc.md`
- `opencode.jsonc`

`git diff --ignore-cr-at-eol --exit-code` confirmed there were no substantive working-tree differences.

The complete existing suite passed without observed regressions in planning, direct OpenCode execution, locking, or the tested supervised SDLC flow.

### Read-only compliance

- No repository files modified.
- No repository commits created.
- No real LLM requests executed.
- No OpenSpec changes archived.
- No subsequent milestone started.
- Additional verification used in-memory SQLite, offline adapters, and controlled evidence.

## 5. Final verdict

# BLOCKED

Nine original findings are resolved. **H1, H2, M3, and M4 remain partially resolved.**

The implementation has improved significantly, but the successful test suite does not establish complete execution-invariant consistency.

Before approval, address F1–F5, add regression coverage for the demonstrated cases, and repeat independent verification against the updated implementation. The OpenSpec change should remain active.
