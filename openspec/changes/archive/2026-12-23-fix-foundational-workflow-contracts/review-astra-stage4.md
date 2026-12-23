# Stage 4 independent follow-up review

**Final verdict — BLOCKED**

Reviewed `412c5b6..1af3764` against the [previous independent review](review-astra-foundation-followup.md).

Stage 4 closes all three previously demonstrated bypasses. However, independent testing uncovered a remaining workflow classification bypass that prevents final acceptance.

## 1. Resolution status

| Finding | Status | Assessment |
|---|---|---|
| M4 — Mandatory diff enforcement | **Partially resolved** | Canonical SDLC plans are protected, but malformed SDLC plans can bypass enforcement. |
| M1 — Authoritative review diff | **Partially resolved** | Existing provenance guarantees remain sound. Mandatory delivery is still avoidable. |

## 2. Blocking finding

### M4 — Workflow classification fails open

**Location:** [harness/run_state.py:552–556](../../../harness/run_state.py#L552-L556)

```python
review = by_id.get("code-review")
if review is None or review.role != "code-reviewer":
    return
```

The validator requires an exact match of both identifiers before enforcing the mandatory handoff.

I independently reproduced two bypasses using the historical revision-only workflow.

| Malformed SDLC plan | Workflow validation | SQLite persistence | Offline execution |
|---|---|---|---|
| Reviewer stage renamed to `code-reveiw`, retaining `code-reviewer` | Accepted | Accepted | Completed |
| Canonical `code-review` stage assigned `security-reviewer` | Accepted | Accepted | Completed |

Both execution probes completed Integration and review without supplying `code-review-diff`.

The first case is particularly significant because the actual Code Reviewer role executes without authoritative diff evidence.

The implementation follows the exact-pair classification described in the Stage 4 design. That classification is insufficient to satisfy the requested malformed-workflow protection.

**Required correction:** Reject inconsistent SDLC reviewer identities before persistence while retaining genuinely generic orchestration plans. Add regression coverage for both demonstrated variants and clarify the OpenSpec classification requirement accordingly.

## 3. Independent regression probes

All three original M4 reproduction cases now pass.

| Probe | Result |
|---|---|
| Original historical revision-only SDLC workflow from `ab3bfe0` | PASS — rejected |
| Diff removed from Integration and Code Reviewer | PASS — rejected |
| Diff removed only from Code Reviewer | PASS — rejected |
| Diff removed only from Integration | PASS — rejected |
| Integrated revision removed from either or both sides | PASS — rejected |
| Rejection before SQLite database creation | PASS |
| Direct Python API enforcement without CLI | PASS |
| Previously persisted legacy run | PASS |
| Generic revision-only orchestration | PASS |
| Malformed reviewer stage identity | **FAIL** |
| Malformed reviewer role identity | **FAIL** |

### Legacy compatibility

I independently created a revision-only run using the actual `412c5b6` implementation in a temporary database, then reopened it using HEAD.

- Integration completed.
- Legacy direct-file review completed.
- No diff input was introduced.
- The serialized persisted plan remained unchanged.

Backward compatibility is confirmed without migration.

## 4. Verification results

| Check | Result |
|---|---|
| Complete offline Python suite | **149 passed**, 0 failures, 0 skips |
| OpenCode planning combinations | 16/16 passed |
| Herdr planning combinations | 16/16 passed |
| Strict OpenSpec validation | 5/5 passed |
| `git diff --check 412c5b6 HEAD` | PASS |
| Existing artifact provenance, recovery, execution state and approval regression coverage | PASS |
| Unrelated CRLF differences | Preserved and excluded |

The four existing working-tree differences remain unchanged.

## 5. Stage 4 task assessment

| Task | Independent assessment |
|---|---|
| 4.1 — Shared creation-boundary enforcement | **PARTIAL** — classification bypass remains |
| 4.2 — Regression and compatibility verification | **PARTIAL** — malformed identity coverage is missing |
| 4.3 — Full validation and roadmap evidence | PASS |

OpenSpec reports 12/12 tasks checked. Independent acceptance remains incomplete.

## 6. Readiness

| Milestone | Assessment |
|---|---|
| OpenSpec archival | **BLOCKED** |
| Supervised real-provider OpenCode E2E | **BLOCKED** pending final foundational acceptance |

No additional blocking regressions were identified in the reviewed range. Previously accepted H1, M2, M3, L1 and L2 remain accepted. L3 remains deferred.

**Final verdict — BLOCKED.** One targeted correction to SDLC contract classification and corresponding regression coverage remains necessary.

The review was read-only. No repository files were modified, no commits were created, no real LLM requests were executed, and no subsequent milestones were started.
