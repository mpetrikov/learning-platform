# Independent follow-up review — BLOCKED

**Change:** `fix-foundational-workflow-contracts`\
**Reviewed range:** `ab3bfe0..412c5b6`\
**Scope:** Four commits, 28 changed files, all three implementation stages.

The original reviewer publication problem is resolved. The design-system handoff and documentation corrections are also complete. One mandatory correction remains concerning the enforcement of authoritative diff evidence for newly created plans.

## 1. Resolution status

| Finding | Status | Assessment |
|---|---|---|
| H1 — Reviewer permissions and publication | **Resolved** | Read-only permissions preserved. Harness validates and publishes structured reviewer responses. |
| M1 — Authoritative review diff | **Partially resolved** | The standard workflow supplies correct evidence, but newly created plans can omit it. |
| M2 — Design-system handoff | **Resolved** | Conditional handoff verified across both planning modes. |
| M3 — OpenSpec task lifecycle | **Resolved** | Snapshot ownership, immutability and operator reconciliation are documented consistently. |
| L1 — Environment documentation | **Resolved** | Documented versions match the inspected environment. |
| L2 — Model routing | **Resolved** | All 11 model configurations and reasoning variants match. |
| L3 — Herdr smoke test | **Correctly deferred** | Explicitly tracked in the existing adapter change, task 3.2. |

## 2. Independent verification

| Check | Result |
|---|---|
| Complete offline Python suite | **146 passed**, 0 failures, 0 skips |
| Test duration | 57.161 seconds |
| Scope and planning-mode matrix | **32/32 passed** |
| Strict OpenSpec validation | **5/5 passed** |
| Effective OpenCode 1.19.6 reviewer configuration | **Passed** |
| Independent response normalization probes | **Passed** |
| Agent model and variant comparison | **11/11 matched** |
| Repeated baseline-to-HEAD diff generation | **Identical bytes** |
| Identical-commit diff | **Empty as expected** |
| Git range whitespace checks | **Passed** |
| New-plan diff enforcement probes | **Failed** |

The four existing working-tree differences were preserved and excluded from the review. `git diff --ignore-cr-at-eol` confirmed they contain only carriage-return differences.

- `.gitignore`
- `AGENTS.md`
- `harness/workflows/sdlc.md`
- `opencode.jsonc`

## 3. Mandatory correction

### M4 — Newly created plans can bypass mandatory diff evidence

**Severity:** Medium — blocking\
**Related finding:** M1

**Affected locations**

| File | Lines |
|---|---:|
| `harness/workflow.py` | 47–89, 139–147 |
| `harness/run_state.py` | 532–551, 775–794 |
| `harness/checks.py` | 13–19, 43–66 |
| `harness/tests/test_reviewer.py` | 53–76 |

#### Evidence

The integration handler accepts a revision-only output contract to preserve compatibility with previously persisted plans.

However, the plan creation and validation paths do not establish whether that contract belongs to a previously persisted run.

I independently constructed and validated three plans in memory, then passed them through the serialization and deserialization functions used by `RunStore.create()`.

| Plan | Integration produces diff | Code review requires diff | Accepted |
|---|---|---|---|
| Original baseline workflow | No | No | Yes |
| Updated workflow with diff removed | No | No | Yes |
| Updated workflow with diff removed only from reviewer inputs | Yes | No | Yes |

Both modified current workflows retained `review-response-v1`.

The existing reviewer tests independently demonstrate that a freshly created revision-only integration plan can execute a structured code review successfully. Their fixture deliberately removes the diff dependency.

#### Practical impact

A newly created supervised plan using the Python API can complete code review without handing the reviewer authoritative baseline-to-candidate evidence.

The checked-in default workflow is correct across all 32 combinations. The defect affects enforcement at the plan creation boundary and permits a future workflow regression or stale plan definition to recreate M1.

This does not require modifying historical SQLite records.

#### Recommended correction

- Enforce the current SDLC evidence requirements when creating new supervised SDLC runs.
- Require integration to produce `code-review-diff` and Code Reviewer to consume it alongside `integrated-revision`.
- Preserve historical contract acceptance when loading previously persisted runs.
- Keep generic orchestration plans independent of SDLC-specific requirements through an explicit workflow contract or equivalent scoped validation.
- Add negative regression tests for newly created plans missing either side of the diff handoff.

The compatibility decision should distinguish historical runs from newly created runs.

## 4. Detailed assessment

### H1 — Reviewer publication

**Resolved within the documented trusted-local-workspace boundary.**

The implementation correctly separates model output from filesystem publication.

- All three reviewers retain effective `edit`, `bash`, and `task` denials.
- The supervised prompt supplies the expected artifact identities and report template.
- The parser rejects duplicate keys, foreign artifacts, malformed findings, invalid booleans and mismatched identities.
- Both response values are validated before publication begins.
- Destination selection comes from the saved artifact mapping.
- Existing files, unsafe paths, symbolic links, hard-linked outputs and overlapping artifact destinations are rejected.
- Publication uses directory-relative filesystem operations and exclusive creation.
- A partial publication cannot establish successful completion.
- Recovery requires the recorded publication evidence and verifies its contents.
- Valid negative review results remain available as evidence and prevent quality-gate passage.
- QA retains its existing file-based contract.

The publication mechanism resides in the backend-neutral orchestration layer. No OpenCode-specific filesystem permission expansion was introduced.

#### OpenCode response boundary

I independently passed synthetic OpenCode-format event streams through the actual `_normalize()` implementation and then through `_response_bytes()` for all three reviewers.

| Response form | Result |
|---|---|
| Structured JSON divided between text events | Accepted |
| Separate reasoning event alongside structured text | Accepted |
| Extra conversational text preceding JSON | Rejected |

The adapter concatenates text fragments and excludes reasoning fragments. This is compatible with the structured parser when the resulting text contains exactly one JSON object.

Whether the configured models consistently produce that response after interactive tool use requires live verification. There is no offline evidence establishing an inherent incompatibility.

### M1 — Diff generation and provenance

The standard implementation is sound apart from M4.

`harness/artifacts.py:221–233` uses explicit Git comparison options, verified commit identities, candidate attributes, binary patch support and disabled external diff and text conversion.

The implementation covers:

- Multiple implementation commits.
- Added, modified and deleted files.
- Binary changes.
- Empty committed differences.
- Exclusion of uncommitted contents.
- Candidate checkout verification.
- Recorded diff digests and changed-evidence rejection.
- Interrupted integration recovery.

My independent comparison of the actual reviewed range produced identical 164,575-byte patches on repeated execution. Comparing HEAD with itself produced an empty patch.

The existing tests also exercise stale checkout rejection and persistent invalidation after modified diff contents are restored.

### M2 — Design-system handoff

**Resolved.**

The planner receives the original `design-system` binding through the conditional UX/UI dependency.

Independent enumeration of every scope combination in OpenCode and Herdr planning modes confirmed that:

- UI planning includes the design system.
- Non-UI planning excludes it.
- Architecture approval precedes planning.
- Applicable UX/UI approval precedes planning.
- Stage dependencies remain ordered correctly.

### M3 — Task lifecycle

**Resolved as an operator-managed lifecycle.**

The updated shared instructions, planner role, developer roles, QA role, SDLC workflow and operator documentation consistently distinguish the immutable execution snapshot from editable OpenSpec progress tracking.

The documented procedure is compatible with existing artifact hashing and validation.

The operator remains responsible for selecting distinct paths and reconciling verified outcomes after closure. Automatic synchronization is outside the implemented contract.

### L1 — Environment setup

**Resolved.**

The inspected environment matched the documented qualification baseline.

| Component | Verified |
|---|---|
| Ubuntu | 24.04.3 LTS |
| Kernel | 6.6.87.2-microsoft-standard-WSL2 |
| Filesystem | ext4 |
| Python | 3.12.3 |
| Git | 2.43.0 |
| Node.js | 24.24.0 |
| npm | 11.21.3 |
| OpenSpec | 2.4.1 |
| OpenCode | 1.19.6 |

The non-interactive PATH guidance was necessary and effective in the review environment. Provider authentication and credential-handling instructions are adequately documented.

### L2 — Model routing

**Resolved.**

All 11 documented model and variant selections matched `opencode.jsonc`.

The documentation accurately distinguishes fixed role assignments, standalone model overrides, direct CLI overrides and the absence of automatic complexity-based routing.

Provider entitlement remains unverified.

### L3 — Herdr smoke test

**Correctly deferred.**

`openspec/changes/add-herdr-execution-adapter/tasks.md:21` explicitly tracks the reproducible milestone 7 smoke procedure in task 3.2, including qualification details and expected evidence.

No implementation is required in the current change.

## 5. OpenSpec task assessment

| Task | Independent assessment |
|---|---|
| 1.1 — Reviewer response contract | PASS |
| 1.2 — Controlled publication | PASS |
| 1.3 — Reviewer regression coverage | PASS |
| 2.1 — Deterministic diff and compatibility | **PARTIAL — M4** |
| 2.2 — Diff regression coverage | PASS |
| 2.3 — Design-system handoff | PASS |
| 3.1 — Task evidence lifecycle | PASS |
| 3.2 — Environment and model documentation | PASS |
| 3.3 — Offline verification | PASS |

OpenSpec reports **9/9 checked**. Independent acceptance establishes **8 fully satisfied tasks and one partially satisfied task**.

## 6. Compatibility with orchestration guarantees

| Guarantee | Assessment |
|---|---|
| Backend independence | Preserved |
| Execution state consistency | Preserved |
| Reviewer artifact provenance | Preserved |
| Mandatory diff provenance | Conditional on plan definition |
| Approval lifecycle | Preserved |
| Release integrity | No additional regression identified |
| Versioned deterministic gate evidence | Preserved |
| Interrupted recovery without replay | Preserved |
| Previously persisted plan inspection | Preserved |
| QA compatibility | Preserved |

I found no additional blocking regression in the affected orchestration boundaries.

## 7. Non-blocking observations

- **Strict response formatting:** A model that emits preliminary conversational text will fail publication safely. The real-provider E2E should explicitly observe this behavior.
- **Publication interruption:** A crash between filesystem publication and persistence of the verified checkpoint can require stopping the run. The documentation describes this conservative recovery behavior.
- **Environment qualification:** Effective permission inspection establishes the configured rules. Live model behavior and account entitlement remain separate qualification concerns.

## 8. Real-provider E2E readiness

The standard checked-in workflow is technically suitable for a supervised provider experiment. Formal milestone readiness remains blocked by M4.

After correcting new-plan enforcement, rerun the offline suite and matrix with regression tests covering both legacy loading and fresh-plan rejection. The subsequent supervised E2E should verify actual reviewer response formatting, read-only artifact access, publication and quality-gate progression.

No live inference, Herdr session, repository modification, commit or archival operation was performed.

---

# Final verdict — BLOCKED

**One mandatory correction remains.** Enforce authoritative diff evidence for newly created supervised SDLC plans while preserving previously persisted contracts.

H1, M2, M3, L1 and L2 are resolved. L3 is correctly deferred. M1 remains partially resolved because of the demonstrated new-plan compatibility gap.
