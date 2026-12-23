# Stage 8 independent follow-up review

**Final verdict — BLOCKED**

**Change** `add-supervised-opencode-orchestration`\
**Reviewed range** `1291a1e..dd1ccb3` (HEAD)

Stage 8 resolves four of the five targeted findings. The remaining blocker concerns trusted deterministic gate results persisted before Stage 8. Independent cross-version probes demonstrated that these results can still authorize recovery, dependent execution, and run completion.

## 1. Resolution status — F1–F5

| Finding | Severity | Status | Assessment |
|---|---|---|---|
| F1 — Execution outcome consistency | High | **RESOLVED** | Contradictory adapter outcomes are rejected on mutation and reopening. Malformed live results leave attempts interrupted. |
| F2 — Transitive integrated revision verification | High | **RESOLVED** | Checkout drift blocks indirect dependents, recovery, approvals, and completion. Restoration permits progression. |
| F3 — Strict deterministic handler result validation | High | **PARTIALLY RESOLVED** | New malformed results are rejected. Previously persisted malformed passes remain trusted. |
| F4 — Persisted agent artifact production evidence | High | **RESOLVED** | Missing or contradictory production evidence blocks progression while preserving inspection. |
| F5 — Strict approval input validation | Medium | **RESOLVED** | Invalid decisions and identities are rejected before evidence revalidation or publication. |

### F1 — Execution outcome consistency

Reviewed [execution.py](../../../harness/execution.py), [run_state.py](../../../harness/run_state.py#L258), and the corresponding orchestration and store regression tests.

Independent probes confirmed:

- All six unsuccessful adapter statuses were rejected when paired with a successful stage.
- Reopening contradictory persisted outcomes blocked execution.
- A nonfinite adapter duration left the attempt interrupted without automatic replay.
- Successful execution followed by rejected artifact evidence retained the adapter result and recorded a distinct completion failure.

**Assessment — RESOLVED.**

### F2 — Transitive integrated revision verification

Reviewed [run_state.py](../../../harness/run_state.py#L370), [stage_evidence.py](../../../harness/stage_evidence.py#L79), and the expanded gate provenance tests.

Independent controlled-Git probes produced the expected results.

| Operation | Observed result |
|---|---|
| Indirect dependent with different HEAD | BLOCKED |
| Interrupted recovery with dirty checkout | Rejected |
| Approval inspection with different HEAD | BLOCKED |
| Approval recording with different HEAD | Rejected |
| Completion with different HEAD | BLOCKED |
| Completion after restoring candidate | RUN_COMPLETE |

A separate probe changed deterministic input evidence after approval. Both gate and approval invalidations persisted after restoring the original digest.

**Assessment — RESOLVED.**

### F3 — Strict deterministic handler result validation

Reviewed [orchestration.py](../../../harness/orchestration.py#L145), [run_state.py](../../../harness/run_state.py#L961), and the malformed-result regression tests.

Fresh executions correctly reject malformed decisions, diagnostics, and evidence claims. Interrupted attempts created from malformed decisions lack a trusted pass and cannot recover successfully.

However, the persisted v2 representation cannot distinguish passes established through the previous truthiness-based implementation from those established through strict validation.

The cross-version reproduction below confirms this remains exploitable through ordinary recovery and advancement operations.

**Assessment — PARTIALLY RESOLVED.**

### F4 — Persisted agent artifact production evidence

Reviewed [stage_evidence.py](../../../harness/stage_evidence.py#L217), the shared gate verification path, and the new legacy-state regression tests.

Independent probes confirmed:

| Saved production evidence | Observed result |
|---|---|
| Missing starting snapshot | BLOCKED |
| Unchanged generated output | BLOCKED |
| Changed generated output with valid history | COMPLETED |
| Explicitly reused unchanged original | COMPLETED |
| Changed reused original | BLOCKED |
| Untouched pre-existing output during normal execution | BLOCKED |

Insufficient legacy evidence remained available for inspection.

**Assessment — RESOLVED.**

### F5 — Strict approval input validation

Reviewed [run_state.py](../../../harness/run_state.py#L895) and [test_approvals.py](../../../harness/tests/test_approvals.py#L91).

Independent probes rejected `"false"`, integers, `None`, lists, and dictionaries.

The serialized SQLite database remained byte-for-byte unchanged. The receipt publication function was never called.

The regression tests additionally cover malformed identities and invalid decisions against previously approved evidence.

**Assessment — RESOLVED.**

## 2. Original Astra findings

| Finding | Previous status | Final status |
|---|---|---|
| H1 — Recovery accepts unverified completion | Partially resolved | **PARTIALLY RESOLVED** |
| H2 — Changed check inputs can leave release eligible | Partially resolved | **RESOLVED** |
| M3 — Store accepts inconsistent stage history | Partially resolved | **RESOLVED** |
| M4 — Files counted as produced without proof | Partially resolved | **RESOLVED** |

H1 remains open through the persisted deterministic-pass issue. The other three findings are fully resolved within the reviewed scope.

## 3. New finding

### F6 — HIGH · Legacy malformed deterministic passes remain authoritative

**Affected locations**

- [run_state.py:249–255](../../../harness/run_state.py#L249) — persisted gate-pass validation.
- [run_state.py:672–683](../../../harness/run_state.py#L672) — saved-state validation.
- [run_state.py:812–815](../../../harness/run_state.py#L812) — interrupted recovery.
- [run_state.py:990–993](../../../harness/run_state.py#L990) — trusted-pass persistence.

**Root cause**

Both revisions persist a trusted gate pass using the same representation.

```json
{
  "attempt_id": "<attempt-id>",
  "artifacts": {}
}
```

Stage 8 strengthens live handler validation but retains the existing schema and pass representation. A previously accepted malformed decision therefore remains indistinguishable from a strictly validated positive result.

#### Independent reproduction

I loaded the actual `1291a1e` harness modules directly from Git into an isolated Python namespace. Both revisions used in-memory SQLite and offline mock adapters.

1. Create a deterministic gate followed by a dependent agent.
2. Execute the gate using the baseline implementation with `CheckResult(passed="false")`.
3. Transfer the resulting SQLite database unchanged into the HEAD implementation.
4. Attempt normal advancement or interrupted recovery.
5. Advance through completion.

Two separate reproductions succeeded.

| Operation | Completed legacy gate | Interrupted legacy gate |
|---|---|---|
| Baseline handler decision | `"false"` | `"false"` |
| Baseline outcome | COMPLETED | INTERRUPTED |
| HEAD accepts saved state | Yes | Yes |
| HEAD accepts recovery | N/A | SUCCEEDED |
| Dependent execution | COMPLETED | COMPLETED |
| Adapter dispatches | 1 | 1 |
| Final advancement | RUN_COMPLETE | RUN_COMPLETE |

The interrupted case simulated failure immediately after persisting the trusted pass and before committing the final outcome.

No gate evidence was manually fabricated or edited during the cross-version transfer.

**Impact**

An existing v2 run can continue relying on a deterministic result that Stage 8 would reject if submitted today. This defeats the intended recovery guarantee and allows dependent work without a demonstrably valid passing decision.

The defect originates in the previous implementation and survives Stage 8 through backward compatibility.

**Recommended correction**

- Introduce a distinguishable persisted representation for strictly validated gate passes.
- Preserve older records for inspection.
- Prevent unverifiable legacy passes from authorizing recovery, dependent execution, or completion.
- Add cross-version regression tests covering both completed and interrupted legacy passes.
- Preserve recovery for valid passes established under the hardened contract.

This should remain a focused correction to execution evidence semantics.

## 4. Regression assessment

| Area | Result |
|---|---|
| Normal deterministic result validation | PASS |
| Newly interrupted deterministic recovery | PASS |
| Legacy deterministic recovery | **FAIL** |
| Persisted adapter outcome consistency | PASS |
| Transitive candidate checkout verification | PASS |
| Durable evidence invalidation | PASS |
| Agent production provenance | PASS |
| Original artifact reuse | PASS |
| Approval input validation | PASS |
| Approval receipt preservation | PASS |
| Completion with checkout drift | PASS |
| Completion relying on legacy malformed passes | **FAIL** |

No additional blocking regression was identified within the targeted scope.

## 5. Verification results

| Check | Result |
|---|---|
| Complete offline Python suite | **PASS — 123/123** |
| Suite duration | 30.756 seconds |
| Strict validation of reviewed change | **PASS** |
| Strict validation of all OpenSpec items | **PASS — 4/4** |
| OpenSpec task completion | 26/26 |
| Git diff check — `1291a1e..HEAD` | **FAIL — two whitespace warnings** |
| Git diff check — harness implementation | **PASS** |
| Staged Git diff check | **PASS** |
| CRLF-aware working-tree check | **PASS** |
| Independent Stage 8 probes | **FAIL — F6** |

The commit-range whitespace warnings are confined to [review-astra-followup.md:3–4](review-astra-followup.md#L3). Both are Markdown hard-break spaces. They are non-blocking.

The four pre-existing working-tree line-ending differences remained unchanged. Git confirmed no substantive working-tree differences when ignoring carriage returns at line endings.

### Non-blocking architectural improvement

Consider extracting persisted execution and gate-evidence validation into a dedicated module with an explicit evidence-format compatibility policy. This would make future changes to trust semantics easier to review and test independently of SQLite lifecycle management.

A broader architectural redesign is unnecessary for this correction.

### Read-only compliance

- No repository files modified.
- No commits created.
- No real LLM requests executed.
- No change archived.
- No subsequent milestone started.

## 6. Final verdict

# BLOCKED

**Four of five Stage 8 findings are resolved. Three of four previously partially resolved Astra findings are now fully resolved.**

F3 and H1 remain partially resolved because legacy malformed deterministic passes can still authorize execution and completion.

Keep the OpenSpec change active until F6 is corrected and both cross-version regression scenarios pass independently.
