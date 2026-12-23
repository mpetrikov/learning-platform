# Harness foundational architecture review

**Final verdict — BLOCKED**

The foundations are largely sound. OpenSpec, the workflow planner, role definitions, and supervised orchestration contracts are structurally consistent. However, the current OpenCode reviewer permissions prevent mandatory review artifacts from being produced through the supported execution path.

This is a confirmed configuration defect that affects every supervised workflow, including backend-only changes.

| Severity | Findings | Mandatory corrections |
|---|---:|---:|
| Critical | 0 | 0 |
| High | 1 | 1 |
| Medium | 3 | 2 |
| Low | 3 | 0 |
| **Total** | **7** | **3** |

Reviewed revision `ab3bfe0`, including the current working tree. The four existing CRLF differences were preserved and excluded from the assessment.

The review covered milestones 1–7 and their compatibility with milestone 8's public contracts. I did not repeat the internal orchestration implementation review.

---

## 1. Milestone assessment

| Milestone | Assessment | Summary |
|---|---|---|
| 1. WSL2 development environment | **PASS with observations** | Working environment verified. Reproduction instructions are incomplete. |
| 2. OpenSpec initialization | **PASS** | Correctly initialized, organized, synchronized, and strictly validated. |
| 3. Shared AGENTS.md instructions | **PASS with observations** | Appropriate engineering and security principles. A task synchronization ambiguity remains. |
| 4. Provider configuration | **BLOCKED** | Models and roles resolve correctly. Reviewer permissions conflict with mandatory output contracts. |
| 5. SDLC workflow design | **Requires correction** | Stage ordering and gates are sound. Two required artifact handoffs need clarification or correction. |
| 6. Reusable agent roles | **Requires correction** | All 11 roles are present and well separated. Some required inputs are missing from the executable workflow. |
| 7. Herdr integration and smoke testing | **PASS with observations** | Local integration evidence exists. Reproducibility of the original smoke test is limited. |

---

## 2. Mandatory corrections

### H1 — Reviewer permissions prevent required artifact production

**Severity: High · E2E blocker**

**Affected files**

- [opencode.jsonc](./opencode.jsonc#L51) — lines 51–86
- [sdlc.json](./harness/workflows/sdlc.json#L137) — lines 137–183
- [orchestration.py](./harness/orchestration.py#L230) — lines 230–257, public agent prompt contract
- [README.md](./harness/README.md#L94) — lines 94–100
- [Workflow orchestration specification](./openspec/specs/workflow-orchestration/spec.md#L150) — lines 150–161 and 232–234

#### Evidence

All three independent reviewers have the following effective permissions.

```json
"permission": {
  "edit": "deny",
  "bash": "deny",
  "task": "deny"
}
```

I independently verified these permissions using the installed OpenCode CLI's `agent list` command. All three restrictions apply to wildcard targets.

The workflow requires these outputs.

| Reviewer | Required file artifacts |
|---|---|
| Code reviewer | `code-review-findings`, `code-review-result` |
| Design reviewer | `design-review-findings`, `design-review-result` |
| Security reviewer | `security-review-findings`, `security-review-result` |

The supervised agent prompt explicitly instructs the agent to write expected file outputs and produce a JSON report at the supplied path.

The quality gate requires fresh reports containing the correct artifact ID, stage ID, attempt ID, integrated revision, and boolean result.

The current permissions deny the standard mechanisms available to produce those files. The documented execution contract provides no alternative mechanism for converting conversational reviewer output into verified report artifacts.

#### Practical impact

```text
Integration
    │
    ▼
Testing
    │
    ▼
Code review
    │
    ├── Inspect source             Allowed
    ├── Return conversational text Allowed
    └── Write required reports     DENIED
                                    │
                                    ▼
                            Stage cannot complete
                                    │
                                    ▼
                            Quality gate blocked
```

Code review is mandatory in every supported scope. This makes the issue universal.

The additional design and security reviewers encounter the same problem when enabled.

#### Recommended correction

Introduce narrowly scoped write permissions for designated reviewer-owned report locations.

Preserve restrictions against:

- Production source modifications.
- Test modifications.
- Changes to approved requirements and designs.
- Changes to other reviewers' evidence.
- Shell execution and implementation delegation.

Document the distinction between read-only source inspection and authorized report publication.

Add an offline configuration compatibility regression test covering all three reviewers and their required output locations.

**Do not resolve this by granting unrestricted edit or shell access.**

---

### M1 — Code review requires a diff that the workflow does not supply

**Severity: Medium · Mandatory correction**

**Affected files**

- [code-reviewer.md](./harness/roles/code-reviewer.md#L7) — lines 7–11, 29–32
- [sdlc.json](./harness/workflows/sdlc.json#L137) — lines 137–148
- [opencode.jsonc](./opencode.jsonc#L57) — lines 57–61
- [sdlc.json](./harness/workflows/sdlc.json#L2) — line 2

#### Evidence

The code reviewer explicitly requires:

> The exact change revision, diff, surrounding source, tests, and available check results.

The executable workflow supplies:

- `integrated-revision`
- `specifications`
- `acceptance-criteria`
- `technical-design`
- `api-contracts`
- Applicable developer check results

It supplies neither `source-baseline` nor a defined change diff artifact.

The reviewer also has shell execution disabled, preventing ordinary `git diff` inspection through that mechanism.

The integrated revision identifies the candidate commit. It does not independently establish the complete comparison range for a change spanning multiple commits.

#### Practical impact

A reviewer can inspect the current source while lacking authoritative evidence of everything changed since the baseline.

This matters particularly for:

- Multiple implementation commits.
- Combined frontend and backend changes.
- Deleted files.
- Removed validation or authorization checks.
- Regressions introduced before the final implementation commit.

The reviewer is instructed to record missing evidence as a blocker. The current handoff does not guarantee the evidence necessary to fulfill that responsibility.

#### Recommended correction

Supply an authoritative baseline-to-candidate diff as a review artifact, or provide the baseline and a qualified read-only mechanism for generating that comparison.

Ensure the review covers the complete integrated change.

Add an offline regression case involving multiple implementation commits and a deleted file.

---

### M2 — Planner requires original design-system artifacts that its workflow stage omits

**Severity: Medium · Mandatory correction for UI workflows**

**Affected files**

- [planner.md](./harness/roles/planner.md#L7) — lines 7–16
- [sdlc.json](./harness/workflows/sdlc.json#L63) — lines 63–76
- [sdlc.json](./harness/workflows/sdlc.json#L24) — lines 24–30
- [sdlc.json](./harness/workflows/sdlc.json#L98) — lines 98–105
- [ROADMAP.md](./harness/ROADMAP.md#L58) — line 58

#### Evidence

The planner requires original design-system artifacts and must link frontend tasks to original UX/UI artifacts.

When UI design applies, its workflow handoff currently includes:

```json
"ux-ui-design": [
  "ui-specification",
  "user-flows",
  "mockups"
]
```

The `design-system` artifact is absent.

It is already declared as an external artifact and is explicitly supplied to the designer, frontend developer, and design reviewer.

#### Practical impact

The planner cannot rely on the declared stage inputs to locate every original artifact its role requires.

It may discover the design system indirectly through another document, but this is outside the explicit handoff guarantee. It can therefore produce incomplete implementation task references despite a structurally valid plan.

This compromises the roadmap requirement for direct access to original design evidence.

#### Recommended correction

Include `design-system` in the planner's applicable UI artifact handoff.

Keep it conditional so backend-only and non-UI frontend workflows retain their current behavior.

Add a workflow test asserting its presence for UI planning and absence where UI design is outside scope.

---

## 3. Non-blocking improvements and technical debt

### M3 — OpenSpec task synchronization conflicts with immutable stage evidence unless explicitly coordinated

**Severity: Medium · Non-blocking**

**Affected files**

- [AGENTS.md](./AGENTS.md#L9) — line 9
- [planner.md](./harness/roles/planner.md#L20) — lines 20–22
- [sdlc.json](./harness/workflows/sdlc.json#L76) — lines 76, 86, 103, 118 and 131
- [README.md](./harness/README.md#L70) — lines 70 and 96

#### Evidence

`AGENTS.md` requires OpenSpec tasks to remain synchronized with implementation progress.

The planner produces an OpenSpec task list. The executable workflow then consumes `implementation-tasks` during implementation, integration, and testing.

The supervised execution contract rejects changed evidence required by subsequent stages.

The repository does not explain when or how agents should update task completion checkboxes if the original `tasks.md` is bound directly to `implementation-tasks`.

#### Practical impact

An implementation agent following the shared instructions could update a task checkbox and unintentionally invalidate evidence required by a later stage.

This depends on the project's artifact mapping, so it is not a universal execution blocker.

#### Recommended correction

Document the lifecycle of the planning artifact during supervised execution.

Specify which record is immutable during a run, where progress is recorded, and when the OpenSpec task list is reconciled.

Clarify ownership of that reconciliation.

---

### L1 — Development environment bootstrap is incompletely documented

**Severity: Low**

**Affected files**

- [README.md](./harness/README.md#L3) — lines 3, 25, 104–105 and 166–175
- [ROADMAP.md](./harness/ROADMAP.md#L5) — lines 5–8
- [OpenSpec configuration](./openspec/config.yaml#L1) — lines 1–2

#### Evidence

The repository documents Python 3.12 and qualified OpenCode 1.19.6 behavior.

The review environment also uses:

| Component | Verified version |
|---|---|
| WSL | WSL2 |
| Ubuntu | 24.04.3 LTS |
| Linux kernel | 6.6.87.2-microsoft-standard-WSL2 |
| Python | 3.12.3 |
| Git | 2.43.0 |
| Node.js | 24.24.0 |
| OpenSpec | 2.4.1 |
| OpenCode | 1.19.6 |

The non-interactive WSL environment initially lacked the nvm-managed CLI directory in `PATH`. Explicitly selecting the installed Node directory resolved this.

There is no complete repository-owned bootstrap sequence covering the required tools, CLI discovery, and provider setup.

#### Practical impact

A fresh workstation or non-interactive supervisor can have working Python planning and tests while failing to locate OpenSpec or OpenCode.

#### Recommended correction

Add a concise environment setup and verification section covering required versions, local filesystem requirements, CLI discovery, provider authentication, and offline checks.

---

### L2 — Task-complexity-based model routing remains undocumented

**Severity: Low**

**Affected files**

- [ROADMAP.md](./harness/ROADMAP.md#L60) — line 60
- [opencode.jsonc](./opencode.jsonc#L3) — lines 3–92
- [README.md](./harness/README.md#L113) — lines 113–119

#### Evidence

The roadmap requires routing based on role and task complexity.

The current configuration implements role-based model selection and fixed OpenAI reasoning variants. The standalone execution contract supports an explicit model override.

No documented complexity classification or supervised complexity-selection policy was found.

#### Practical impact

A routine architecture task and a difficult architecture task use the same configured model and reasoning variant unless externally overridden.

This does not prevent supported sequential execution.

#### Recommended correction

Clarify whether task complexity is intentionally represented by static role defaults, selected manually by an operator, or planned for a subsequent milestone.

No dynamic routing subsystem is necessary to resolve the documentation ambiguity.

---

### L3 — Herdr smoke-test evidence is limited in reproducibility

**Severity: Low**

**Affected files**

- [ROADMAP.md](./harness/ROADMAP.md#L11) — line 11
- [Herdr design](./openspec/changes/add-herdr-execution-adapter/design.md#L7) — lines 7–9
- [Herdr tasks](./openspec/changes/add-herdr-execution-adapter/tasks.md#L7) — line 7

#### Evidence

The repository records Herdr 0.9.5 inspection and disposable-session observations confirming workspace and pane cleanup behavior.

The local OpenCode environment contains Herdr integration components.

However, the original milestone 7 smoke test has no standalone repository-owned procedure containing the complete configuration prerequisites, commands, expected results, and observed results.

The active adapter proposal correctly schedules more extensive qualification separately.

#### Practical impact

A new maintainer cannot fully reproduce the original integration assessment using repository documentation alone.

This does not invalidate the recorded observations or block direct OpenCode execution.

#### Recommended correction

Preserve a short, sanitized smoke-test record describing the original integration scope and results.

Keep adapter qualification in its existing OpenSpec change.

---

## 4. Development environment and OpenSpec

### Repository organization

The current organization is appropriate for the implemented capabilities.

```text
AGENTS.md
opencode.jsonc

harness/
├── README.md
├── ROADMAP.md
├── roles/
├── workflows/
├── tests/
└── Python harness modules

openspec/
├── config.yaml
├── specs/
│   ├── agent-execution/
│   ├── workflow-orchestration/
│   └── workflow-planning/
└── changes/
    ├── add-herdr-execution-adapter/
    └── archive/
```

### Specification consistency

I compared the current durable specification requirements against their corresponding archived specification deltas.

| Specification | Requirements | Archived change | Result |
|---|---:|---|---|
| `workflow-planning` | 5 | `2026-12-20-workflow-planning-engine` | Exact match |
| `agent-execution` | 10 | `2026-12-20-add-opencode-execution-adapter` | Exact match |
| `workflow-orchestration` | 24 | `2026-12-23-add-supervised-opencode-orchestration` | Exact match |

All **39 requirements** match their archived counterparts.

Archived task completion was also checked.

| Archived change | Completed tasks |
|---|---:|
| Workflow planning | 6/6 |
| OpenCode execution adapter | 13/13 |
| Supervised orchestration | 29/29 |
| **Total** | **48/48** |

The only active OpenSpec change is `add-herdr-execution-adapter`, with **0/8 tasks completed**.

That status agrees with the roadmap's deferred adapter implementation.

No OpenSpec initialization, synchronization, or archive consistency defect was found.

---

## 5. Shared instructions and instruction precedence

The repository has one tracked `AGENTS.md` and 11 project-owned role definitions.

The instructions establish a coherent division of responsibility.

| Instruction source | Responsibility |
|---|---|
| `AGENTS.md` | Shared engineering, security, collaboration, and lifecycle rules |
| OpenSpec | Requirements and change-specific decisions |
| `sdlc.md` | Lifecycle principles, approval rules, and responsibilities |
| `sdlc.json` | Executable dependencies, scope conditions, and artifact contracts |
| Role Markdown files | Stage-specific responsibilities and boundaries |
| OpenCode configuration | Provider-specific role loading, models, and permissions |
| Supervised stage request | Current stage, original artifact references, and expected outputs |

### Positive observations

- Shared instructions explicitly require repository-based context.
- Agents are prohibited from relying on previous agent sessions.
- Original artifacts take precedence over conversational summaries.
- Architecture approval requirements are consistent across the relevant documents.
- Implementation and independent verification responsibilities are separated.
- Security guidance covers secrets, untrusted inputs, and isolation.

Some requirements are intentionally repeated in role prompts. This supports independent execution and does not create a defect by itself.

The material ambiguity is task synchronization, described in M3.

The workflow's discussion of future parallel execution, feedback loops, and observability is consistent with its role as a lifecycle design document. I did not classify those deferred capabilities as missing implementation.

---

## 6. Provider configuration and model routing

### Effective configuration

I verified the project configuration using the installed OpenCode CLI and its local model catalog.

All 11 configured agents:

- Resolve to existing role files.
- Load nonempty prompts.
- Resolve as `all` agents, making them eligible for primary execution.
- Have explicit model selections.
- Match the workflow role identifiers.

| Role | Provider/model | Reasoning variant |
|---|---|---|
| Product analyst | `openai/gpt-6.2-sol` | medium |
| UX/UI designer | `openai/gpt-6.3-astra` | high |
| Architect | `openai/gpt-6.2-sol` | high |
| Planner | `openai/gpt-6.2-sol` | medium |
| Frontend developer | `deepseek/deepseek-flash` | Provider default |
| Backend developer | `deepseek/deepseek-flash` | Provider default |
| QA engineer | `deepseek/deepseek-flash` | Provider default |
| Code reviewer | `openai/gpt-6.2-sol` | high |
| Design reviewer | `openai/gpt-6.2-sol` | medium |
| Security reviewer | `openai/gpt-6.3-astra` | high |
| Release engineer | `deepseek/deepseek-flash` | Provider default |

The global default is `deepseek/deepseek-flash`.

### Provider independence

**PASS.**

Provider-specific model identifiers and reasoning variants remain in OpenCode configuration.

The workflow and role definitions remain provider-independent. The shared execution contract supports an optional model override without embedding provider-specific routing into the workflow.

The proposed Herdr approach preserves this separation by delegating single-prompt execution to an adapter behind the shared contract.

### Credential handling

**PASS within the reviewed scope.**

- Both OpenAI and DeepSeek authentication entries were discoverable locally.
- No credential values were displayed during verification.
- No hardcoded credentials were identified in tracked files by the targeted secret-pattern scan.
- `.env` and `.env.*` are ignored.
- Local `.harness/` execution state is ignored.
- No tracked private key or credential file was identified.

The repository contains a tracked historical session export, `session-ses_d6f4.md`. The targeted scan did not identify credentials in it. Future session exports should continue to receive explicit secret review before inclusion.

### Verification limitations

The local model catalog recognizes every configured model, and OpenCode loads the configured reasoning variants.

Offline verification cannot establish:

- Current provider account entitlement.
- Credential validity against remote services.
- Remote acceptance of every reasoning variant.
- Actual model selection during live inference.
- Provider availability or rate limits.

These remain live E2E verification items. I found no evidence justifying a provider-model incompatibility finding.

---

## 7. SDLC workflow and artifact compatibility

### Stage ordering

The full-scope OpenCode plan produces the expected sequence.

```text
Requirements
    ↓
Human requirements approval
    ↓
UX/UI design
    ↓
Human UX/UI approval
    ↓
Architecture
    ↓
Human architecture approval
    ↓
Planning
    ↓
Backend implementation
    ↓
Frontend implementation
    ↓
Integration
    ↓
Independent testing
    ↓
Code review
    ↓
Design review
    ↓
Security review
    ↓
Quality gate
    ↓
Release verification
    ↓
Human release approval
```

The planner correctly handles optional stages through the four scope flags.

I independently checked all **16 scope combinations in both modes**, covering 32 generated plans.

### Artifact handoffs

| Handoff | Assessment |
|---|---|
| Requirements → UX/UI | Correct original requirements and approval evidence |
| Requirements → Architecture | Correct specifications, acceptance criteria, and decision |
| UX/UI → Architecture | Original UI specification, flows, and mockups supplied |
| Requirements and architecture → Planning | Correct |
| UX/UI → Planning | **M2 — design system omitted** |
| Planning → Backend | Tasks, original specifications, acceptance criteria, technical design, API contracts, and decisions supplied |
| Planning → Frontend | Original requirements, technical design, applicable UI artifacts, design system, and decisions supplied |
| Implementation → Integration | Applicable source, tests, and check results supplied |
| Integration → QA | Integrated revision, acceptance evidence, and test environment supplied |
| Integration → Code review | **M1 — authoritative diff missing** |
| Integration → Design review | Applicable design originals and integrated revision supplied |
| Integration → Security review | Revision, security-relevant specifications, design, and API contracts supplied |
| Independent reviews → Quality gate | Structurally correct, operationally blocked by H1 |
| Quality gate → Release | Correct gate evidence and applicable findings |
| Release → Human approval | Correct candidate, notes, revision, and quality evidence |

### Implementation context preservation

The implementation handoffs are particularly strong.

Both developers receive original requirements, acceptance criteria, technical design, API contracts, implementation tasks, approval decisions, and source baseline.

The frontend implementation additionally receives original UI specifications, flows, mockups, design system, and UX approval when applicable.

No mandatory redesign of these handoffs is warranted.

### Approval gates

Requirements, architecture, UX/UI, and release decisions remain explicit human responsibilities.

The requirement for architecture and requirements approval on every run is a deliberate planning decision documented in the archived workflow planning design. It is consistent with the current planner.

The release role prepares evidence and requests a human decision. The supervised stage prompt prohibits agents from approving gates themselves. The separate release approval stage preserves that authority.

---

## 8. Reusable agent role assessment

All 11 role definitions were reviewed individually.

| Role | Responsibility and boundary assessment | Result |
|---|---|---|
| Product analyst | Owns requirements, acceptance criteria, ambiguity resolution, and approval status. Avoids prescribing implementation. | PASS |
| UX/UI designer | Owns interaction design, visual specifications, mockups, and design decisions. Separate from implementation and review. | PASS |
| Architect | Owns technical design, interfaces, trade-offs, and significant decisions. Cannot silently redefine requirements. | PASS |
| Planner | Owns task decomposition, dependencies, and original artifact references. | M2, M3 |
| Frontend developer | Owns user-facing implementation and unit tests. Cannot approve independent reviews. | PASS |
| Backend developer | Owns service, domain, data, integration behavior, and unit tests. | PASS |
| QA engineer | Independently verifies acceptance criteria and reports defects. Cannot fix production source to pass tests. | PASS |
| Code reviewer | Independently assesses correctness, maintainability, and test adequacy. | H1, M1 |
| Design reviewer | Independently assesses visual and interaction conformance against approved originals. | H1 |
| Security reviewer | Independently evaluates security-sensitive changes using non-destructive inspection. | H1 |
| Release engineer | Verifies candidate and evidence, prepares rollout and rollback information, and requests approval. | PASS |

### Separation of responsibilities

The design preserves the important boundaries between:

- Requirements definition and technical design.
- UX/UI design and design review.
- Implementation and independent QA.
- Implementation and code review.
- General code review and security review.
- Release preparation and human release authorization.

I found no need for additional foundational roles.

### Application independence

| Application type | Assessment |
|---|---|
| Web application | Supported through frontend, backend, UI design, and applicable security scope. |
| Backend service | Supported through backend scope without frontend or UI requirements. |
| Telegram bot | Supported for service logic, command processing, API integration, persistence, and other backend behavior. |
| Telegram bot with substantial interaction design | Can reuse UX design concepts, but UI scope currently activates frontend implementation and design review together. |

The last case is a scope-model limitation for future application-specific refinement. It does not prevent backend-oriented Telegram bot development.

No learning-platform-specific domain assumptions were found in the reusable roles.

---

## 9. Herdr integration

### Implemented and evidenced

- Herdr planning mode.
- Dependency-aware execution grouping.
- Serialization of source-modifying stages in planned groups.
- Local Herdr 0.9.5 qualification evidence.
- Recorded disposable-session pane and workspace behavior.
- Local OpenCode–Herdr integration components.
- A proposed backend-neutral adapter contract.

### Planned and correctly deferred

- Actual Herdr execution adapter.
- Worker-based prompt execution.
- Private request/result handoff.
- Attempt-owned workspace management.
- Runtime cleanup verification.
- Full integration testing using a fake OpenCode executable.

The active [Herdr adapter proposal](./openspec/changes/add-herdr-execution-adapter/proposal.md), [design](./openspec/changes/add-herdr-execution-adapter/design.md), and [tasks](./openspec/changes/add-herdr-execution-adapter/tasks.md) distinguish these responsibilities appropriately.

### Compatibility assessment

The proposed architecture correctly recognizes that:

- Terminal dispatch acknowledgment does not establish worker completion.
- Rendered terminal contents are insufficient as structured result evidence.
- Herdr pane identities do not replace native model session metadata.
- A Herdr workspace does not automatically provide Git checkout isolation.
- Direct OpenCode execution and Herdr-mediated execution should share result semantics.

The reviewer permission issue would also affect a future Herdr adapter that reuses the same OpenCode role configuration. Correcting it at the provider configuration boundary avoids carrying it into that integration.

No Herdr session was started during this review.

---

## 10. Cross-component compatibility

| Boundary | Result |
|---|---|
| OpenSpec ↔ archived changes | PASS |
| OpenSpec ↔ roadmap | PASS |
| Shared instructions ↔ role responsibilities | PASS with M3 |
| Workflow role IDs ↔ role files | PASS — 11/11 |
| Workflow role IDs ↔ OpenCode agents | PASS — 11/11 |
| OpenCode role prompts ↔ role files | PASS — 11/11 |
| Provider model IDs ↔ local model catalog | PASS |
| Planning modes ↔ applicable stage sets | PASS |
| Approval prerequisites ↔ sequential execution | PASS |
| Implementation ↔ original requirements and architecture | PASS |
| UI planning ↔ original design system | M2 |
| Code review ↔ original change evidence | M1 |
| Reviewer permissions ↔ required file outputs | **FAIL — H1** |
| Quality gate ↔ independent report identities | PASS at contract level |
| Release verification ↔ human release approval | PASS |
| Herdr proposal ↔ common execution contract | PASS at design level |

The primary failure is at the boundary between provider permissions and workflow output requirements.

The existing offline orchestration tests can pass while this configuration defect remains because simulated agent execution can produce files that the configured real reviewer agents cannot write.

This finding does not require reopening the independently reviewed orchestration architecture.

---

## 11. Verification results

### Automated checks

| Check | Result |
|---|---|
| Complete offline unit test discovery | **PASS — 127/127** |
| Test duration | 30.998 seconds |
| Strict OpenSpec validation | **PASS — 4/4** |
| Active OpenSpec changes inspection | PASS |
| Durable specification/archive comparison | PASS — 3/3 |
| Archived task completion | PASS — 48/48 |
| Workflow definition validation | PASS |
| Scope and execution mode combinations | PASS — 32/32 |
| Workflow role file resolution | PASS — 11/11 |
| OpenCode effective configuration loading | PASS |
| OpenCode agent eligibility | PASS — 11/11 |
| Local configured model catalog lookup | PASS — 3/3 |
| Reviewer effective permission inspection | **Confirmed H1** |
| Targeted tracked-file credential scan | No credential matches |
| Git whitespace check excluding CRLF | PASS |
| Git staged diff check | PASS |
| Git normalized content comparison | PASS |
| Working tree preservation | PASS |

### Principal verification commands

```bash
python3 -m unittest discover -v

openspec list --json
openspec list --specs
openspec validate --all --strict

python3 -m harness plan \
  --mode opencode --ui-design --backend --security-sensitive

python3 -m harness plan \
  --mode herdr --frontend --backend --ui-design --security-sensitive

opencode agent list
opencode debug config

git diff --ignore-cr-at-eol --exit-code
git -c core.whitespace=cr-at-eol diff --check
git diff --cached --check
```

Additional read-only checks compared archived requirements, inspected effective permissions, validated model catalog entries, and exercised every scope combination.

### Preserved CRLF differences

| File | Existing working-tree condition |
|---|---|
| `.gitignore` | CRLF |
| `AGENTS.md` | CRLF |
| `harness/workflows/sdlc.md` | CRLF |
| `opencode.jsonc` | Mixed line endings |

All four files have no substantive differences after ignoring carriage returns at line endings.

The same four entries remained in `git status` after verification.

No repository files were modified, no commits were created, no changes were archived, no real LLM requests were executed, and no Herdr sessions were started.

---

## 12. Readiness for a supervised OpenCode E2E run

| Capability | Readiness |
|---|---|
| Development environment | Ready |
| OpenSpec | Ready |
| Provider configuration loading | Ready |
| Remote provider authentication and entitlement | Requires live verification |
| Workflow planning | Ready |
| Requirements and architecture stages | Ready at contract level |
| UI planning | Requires M2 |
| Frontend and backend implementation | Ready at contract level |
| Integration and human approval contracts | Ready |
| Independent QA | Ready at contract level |
| Independent code review | **Blocked by H1 and M1** |
| Design and security review | **Blocked by H1** |
| Quality gate completion | **Blocked by reviewer artifact production** |
| Complete supervised E2E | **BLOCKED** |

### Recommended correction order

1. **H1** — Permit narrowly scoped independent review artifact publication.
2. **M1** — Supply authoritative baseline-to-candidate review evidence.
3. **M2** — Complete the UI planner's original design-system handoff.
4. Add offline compatibility regression coverage for these three corrections.
5. Repeat the complete offline suite and strict OpenSpec validation.
6. Proceed to a supervised real-provider E2E run using a trusted, clean target project and complete artifact mapping.

M3 and the Low findings can be handled separately without delaying the foundational corrections.

The explicitly deferred retries, feedback loops, execution hardening, Herdr adapter, parallel execution, worktree isolation, CI/CD, and observability capabilities were excluded from the blocking assessment.

---

# Final verdict — BLOCKED

The harness has a coherent foundation with well-separated responsibilities, synchronized OpenSpec artifacts, working provider configuration loading, and a validated workflow planner.

**One confirmed configuration defect prevents every supported supervised OpenCode workflow from completing independent code review.** Two additional artifact-contract gaps should be corrected to preserve the intended review and UI planning guarantees.

The necessary corrections are localized to foundational permissions and artifact handoffs. No significant architectural redesign or repetition of the supervised orchestrator's internal review is warranted.
