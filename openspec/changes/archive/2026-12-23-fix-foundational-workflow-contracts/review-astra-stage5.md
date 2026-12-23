# Stage 5 independent follow-up review

**Final verdict — PASS**

Reviewed `1af3764..f3cd79e` against the [Stage 4 independent review](review-astra-stage4.md) and the updated OpenSpec contracts.

Stage 5 resolves both previously demonstrated classification bypasses. Independent testing found no new blocking regressions.

## 1. Resolution status

| Finding | Status | Assessment |
|---|---|---|
| M4 — Fail-open SDLC classification | **RESOLVED** | Reserved identifiers and explicit declarations independently trigger mandatory validation before persistence. |
| M1 — Authoritative review diff | **RESOLVED** | Mandatory delivery of both original review artifacts is enforced for new SDLC plans. Previously accepted provenance guarantees remain intact. |

## 2. Classification review

The implementation in [run_state.py](../../../../harness/run_state.py#L552) correctly separates workflow classification from mandatory contract validation.

| Requirement | Result |
|---|---|
| Classification independent of exact reviewer ID and role pairing | PASS |
| Reserved reviewer identifiers recognized independently | PASS |
| Workflow renaming preserves classification | PASS |
| Active and skipped stages participate in classification | PASS |
| Reserved gate and artifact identifiers recognized | PASS |
| Conflicting generic declarations rejected | PASS |
| Unknown and contradictory declarations rejected | PASS |
| Explicit SDLC requires active canonical Code Review | PASS |
| Integration uniquely produces both mandatory artifacts | PASS |
| Code Reviewer consumes both effective inputs | PASS |
| Validation precedes SQLite persistence | PASS |
| Legitimate generic orchestration remains supported | PASS |

The classification boundary matches the agreed design. A workflow containing neither an SDLC declaration nor reserved SDLC markers legitimately falls outside this contract. I found no justification for requiring broader heuristic classification.

## 3. Independent regression probes

I exercised `RunStore.create()` directly using isolated temporary projects, independently of the CLI.

**All 72 invalid-plan probes were rejected before persistence.** Each rejection left its temporary project directory empty.

| Probe | Observed result |
|---|---|
| `code-reveiw` with `code-reviewer` | Rejected |
| `code-review` with `security-reviewer` | Rejected |
| Explicit SDLC without Code Review | Rejected |
| Explicit SDLC with both reviewer identifiers changed | Rejected |
| Generic declaration containing reserved markers | Rejected |
| Reserved identifiers in skipped stages | Rejected |
| Historical revision-only workflow from `ab3bfe0` | Rejected |
| Missing diff producer, consumer, or both | Rejected |
| Missing revision producer, consumer, or both | Rejected |
| Duplicate mandatory artifact producer | Rejected |
| Missing Integration dependency | Rejected |
| Mandatory inputs available only through inactive dependencies | Rejected |
| Mandatory inputs supplied through active dependencies | Accepted |
| Renamed modern SDLC workflow | Accepted |
| Explicit and implicit generic revision-only plans | Accepted |

Additional probes covered reserved report artifacts appearing independently in outputs, required inputs, and conditional inputs.

### Artifact mapping boundary

I also tested missing project-level artifact mappings separately from missing plan declarations.

A structurally valid plan with a missing `code-review-diff` or `integrated-revision` mapping can be persisted. Both cases subsequently blocked Integration **before an execution attempt began**.

This is consistent with the existing [project-supplied artifact mapping contract](../../../specs/workflow-orchestration/spec.md). The creation-time requirement concerns the declared producer and consumer handoff. Missing runtime mappings remain subject to stage-level validation.

This behavior does not constitute an M4 bypass.

### Historical compatibility

I created a revision-only run using the **actual `412c5b6` implementation** in temporary storage and reopened it using HEAD.

- Integration completed.
- Legacy direct-file Code Review completed using an offline adapter.
- No diff input was introduced.
- The serialized persisted plan remained byte-for-byte unchanged.

Backward compatibility is confirmed without migration or modification of historical evidence.

## 4. Regression boundaries

| Previously established guarantee | Result |
|---|---|
| Artifact provenance | PASS |
| Execution state consistency | PASS |
| Interrupted execution and recovery | PASS |
| Approval lifecycle | PASS |
| Reviewer publication contracts | PASS |
| Backend independence | PASS |
| Historical persisted plan compatibility | PASS |

The reviewed range introduces classification metadata and creation-time enforcement. Existing execution, recovery, approval, publication, and persisted-plan reading mechanisms retain their established behavior.

**No new blocking regressions identified.**

## 5. Verification

| Check | Result |
|---|---|
| Complete offline Python suite | **155 passed**, 0 failures, 0 skips |
| OpenCode planning combinations | **16/16 passed** |
| Herdr planning combinations | **16/16 passed** |
| Independent invalid-plan probes | **72/72 rejected before persistence** |
| Independent valid-plan creation probes | **19/19 accepted** |
| Actual historical implementation compatibility | PASS |
| Strict OpenSpec validation | **5/5 passed** |
| `git diff --check 1af3764 HEAD` | PASS |
| Unrelated CRLF differences | Preserved and excluded |

The four pre-existing working-tree differences remain unchanged.

## 6. Stage 5 task assessment

| Task | Independent assessment |
|---|---|
| 5.1 — Classification separation and previous bypasses | **PASS** |
| 5.2 — Mandatory enforcement, regression coverage and compatibility | **PASS** |
| 5.3 — Complete verification and roadmap evidence | **PASS** |

OpenSpec reports **15/15 tasks complete**. The Stage 5 completion claims are supported by independent verification.

## 7. Readiness

| Milestone | Assessment |
|---|---|
| Foundational workflow contract acceptance | **READY** |
| OpenSpec archival | **READY** |
| Supervised real-provider OpenCode E2E | **READY TO BEGIN** |

Real-provider behavior remains unverified, as expected for this offline acceptance review.

No mandatory corrections remain. Previously accepted foundational findings remain accepted.

**Final verdict — PASS. M4 is resolved and M1 is fully satisfied.**

The review was read-only with respect to the repository. No repository files were modified, no commits were created, no real LLM requests were executed, and no archival or subsequent milestone was started.
