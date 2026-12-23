# Stage 9 independent review — PASS

**Change** `add-supervised-opencode-orchestration`  
**Reviewed range** `dd1ccb3..d301609` (HEAD)  
**Baseline** `review-astra-stage8.md`

Stage 9 resolves all three targeted findings. Independent cross-version verification confirmed that legacy deterministic passes remain inspectable but cannot authorize execution, recovery, approval eligibility, or completion.

## 1. Resolution status

| Finding | Previous status | Review result |
|---|---|---|
| F6 — Legacy malformed deterministic passes remain authoritative | Open | **RESOLVED** |
| F3 — Strict deterministic handler result validation | Partially resolved | **RESOLVED** |
| H1 — Recovery accepts unverified completion | Partially resolved | **RESOLVED** |

The versioned evidence contract closes the compatibility gap identified in Stage 8.

## 2. Independent cross-version verification

I loaded the actual `1291a1e` implementation directly from Git into an isolated Python namespace and generated persisted SQLite databases using offline mock adapters and `CheckResult(passed="false")`.

HEAD reopened those databases unchanged. No legacy evidence was manually fabricated or edited during transfer.

| Scenario | Observed result | Verdict |
|---|---|---|
| Completed legacy pass → dependent agent | BLOCKED, zero dispatches | PASS |
| Completed legacy pass → approval eligibility | BLOCKED | PASS |
| Legacy approval inspection and recording | Rejected, no receipt published | PASS |
| Completed legacy pass → run completion | BLOCKED | PASS |
| Legacy run with already completed dependent → completion | BLOCKED | PASS |
| Legacy gate output consumed without explicit dependency | BLOCKED | PASS |
| Interrupted legacy pass → successful recovery | Rejected | PASS |
| Interrupted legacy pass → normal advancement | INTERRUPTED, zero dispatches | PASS |
| Interrupted legacy pass → operator stop | STOPPED, evidence preserved | PASS |
| Genuine legacy boolean `True` pass | Remains untrusted | PASS |
| Current versioned pass → normal execution | RUN_COMPLETE | PASS |
| Current versioned pass → interrupted recovery | RUN_COMPLETE, no handler replay | PASS |

Legacy databases remained **byte-for-byte unchanged** following inspection and denied operations.

Both positive current-format scenarios executed the deterministic handler exactly once and dispatched the dependent adapter exactly once.

### Malformed evidence

Independent probes additionally tested ten invalid version values against completed, dependent-execution, and interrupted-recovery scenarios.

All **30/30 scenarios** rejected unsupported or malformed evidence. Coverage included nulls, booleans, floats, strings, collections, zero, negative integers, and unsupported positive versions.

Missing versions were independently covered by the genuine legacy databases.

## 3. Shared evidence validator

The shared `_gate_pass()` validator in `harness/run_state.py:250` correctly distinguishes inspectable historical evidence from authoritative current-format evidence.

| Execution boundary | Verification |
|---|---|
| Saved-state loading | Legacy inspection explicitly permitted |
| Trusted-pass persistence | Current format validated before persistence |
| Deterministic stage completion | Current format required |
| Interrupted recovery | Current format required |
| Direct and transitive prerequisites | Current format required |
| Gate-produced artifact consumption | Current format required |
| Approval inspection and recording | Enforced through shared prerequisite verification |
| Run completion | All successful deterministic gates revalidated |

The validator requires an exact supported integer version, matching attempt identity, and valid declared artifact evidence.

The inspection exception is confined to saved-state validation. I found no execution boundary that incorrectly grants authority to unversioned evidence.

### SQLite compatibility

- **SQLite v2 — PASS.** Genuine historical databases reopened without schema migration or automatic evidence upgrades.
- **SQLite v1 — PASS.** Existing preservation tests confirmed rejection without modifying the database or rollback journal.

## 4. New blocking regressions

**None identified within the Stage 9 scope.**

The implementation preserves normal versioned execution, supervised interrupted recovery, legacy inspection, and operator-controlled stopping.

## 5. Verification results

| Check | Result |
|---|---|
| Complete offline Python suite | **PASS — 127/127** |
| Suite duration | 31.457 seconds |
| Independent cross-version scenarios | **PASS — 10/10 probe runs** |
| Independent malformed-version scenarios | **PASS — 30/30** |
| Strict validation of reviewed change | **PASS** |
| Strict validation of all OpenSpec items | **PASS — 4/4** |
| OpenSpec task completion | **29/29** |
| Git diff check `dd1ccb3..HEAD` | **PASS** |
| Harness implementation diff check | **PASS** |
| Staged Git diff check | **PASS** |
| CRLF-aware working-tree diff check | **PASS** |

### Non-blocking observations

The plain working-tree whitespace check reports pre-existing CRLF differences in `.gitignore`, `AGENTS.md`, `harness/workflows/sdlc.md`, and `opencode.jsonc`. Git confirmed no substantive differences after ignoring carriage returns. These files remained unchanged throughout the review.

The committed legacy regression tests reconstruct historical evidence through SQL fixtures. The independent review additionally exercised the genuine historical writer, confirming that those fixtures represent the relevant compatibility scenarios.

## 6. Final verdict

# PASS

**F6, F3, and H1 are fully resolved within the reviewed scope.**

Stage 9 satisfies its gate evidence compatibility requirements. No further corrective work is required for these findings.

The review remained read-only. No repository files were modified, no repository commits were created, no real LLM requests were executed, the change remains active, and no subsequent milestone was started.
