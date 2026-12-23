# ai-harness development roadmap

Harness provides infrastructure for controlled AI execution. SDLC Harness is
its first specialized workflow, for software development.

## Completed

1. WSL2 development environment.
2. OpenSpec initialization.
3. Shared [AGENTS.md](../AGENTS.md) instructions.
4. OpenAI and DeepSeek provider configuration.
5. [SDLC workflow](workflows/sdlc.md) design.
6. Reusable [agent roles](roles/).
7. Herdr integration and smoke testing. [Herdr adapter task 3.2](../openspec/changes/add-herdr-execution-adapter/tasks.md#3-integration-verification) tracks documentation of the original smoke test (foundation review L3).

The independent foundational review passed on revision `f3cd79e` for the implemented scope of milestones 1–7. All mandatory findings are closed, including M1 and M4. L3 remains tracked in Herdr adapter task 3.2. See the [Stage 5 review](../openspec/changes/archive/2026-12-23-fix-foundational-workflow-contracts/review-astra-stage5.md).

## In progress

### 8. SDLC orchestration

- [x] [Workflow planning engine](../openspec/specs/workflow-planning/spec.md). OpenCode and Herdr plans include stage dependencies, artifact handoffs, and approval gates.
- [x] OpenCode execution adapter.

#### Minimal supervised OpenCode orchestration

Implemented and independently reviewed. [Astra Stage 9](../openspec/changes/archive/2026-12-23-add-supervised-opencode-orchestration/review-astra-stage9.md) passed on revision `d301609` with all findings resolved. See the [workflow orchestration specification](../openspec/specs/workflow-orchestration/spec.md).

- [x] Persistent execution state.
- [x] Sequential SDLC orchestrator. Each explicit advance runs at most one stage and verifies original artifact evidence before continuing.
- [x] Runtime approval gates. Operators review original evidence and record a decision before dependent stages can run.
- [x] [Recovery and state consistency](../openspec/changes/archive/2026-12-23-add-supervised-opencode-orchestration/tasks.md#4-recovery--state-consistency). SQLite format 2 validates stage history and verifies interrupted attempts before recording completion.
- [x] [Artifact provenance and deterministic gates](../openspec/changes/archive/2026-12-23-add-supervised-opencode-orchestration/tasks.md#5-artifact-provenance--deterministic-gates). Integration verifies committed implementation evidence. Independent reports carry attempt identity, and stale gate evidence blocks dependent work.
- [x] [Approval lifecycle and release integrity](../openspec/changes/archive/2026-12-23-add-supervised-opencode-orchestration/tasks.md#6-approval-lifecycle--release-integrity). Release approval covers the integrated commit and quality evidence. SQLite preserves decisions and invalidations and supports explicit receipt reconciliation.
- [x] [Operator and agent contracts](../openspec/changes/archive/2026-12-23-add-supervised-opencode-orchestration/tasks.md#7-operator--agent-contracts). OpenCode validates timeouts before recording an attempt. QA and review requests include the JSON report contract for the current attempt and revision.
- [x] [Execution invariant hardening](../openspec/changes/archive/2026-12-23-add-supervised-opencode-orchestration/tasks.md#8-execution-invariant-hardening). The runner validates saved outcomes and agent production evidence, checks the integrated revision for indirect dependents, and requires typed check and approval decisions. All 123 offline tests and strict OpenSpec validation passed.
- [x] [Gate evidence compatibility](../openspec/changes/archive/2026-12-23-add-supervised-opencode-orchestration/tasks.md#9-gate-evidence-compatibility). Versioned deterministic gate passes support supervised recovery. Older passes remain inspectable and cannot authorize work. All 127 offline tests and strict OpenSpec validation passed.
- [x] [Reviewer permissions and report publication](../openspec/changes/archive/2026-12-23-fix-foundational-workflow-contracts/tasks.md#1-reviewer-permissions-h1). Code, design, and security reviewers keep read-only permissions. Harness validates both outputs from the current attempt and publishes them at the stage's mapped paths. All 140 offline tests and strict OpenSpec validation passed.
- [x] [Original artifact handoffs](../openspec/changes/archive/2026-12-23-fix-foundational-workflow-contracts/tasks.md#2-original-artifact-handoffs-m1-and-m2). Code review receives the committed baseline-to-candidate diff, and the planner receives the original design system when UX/UI design applies. All 146 offline tests, all 16 scope combinations in each planning mode, and strict OpenSpec validation passed.
- [x] [Documentation and lifecycle contracts](../openspec/changes/archive/2026-12-23-fix-foundational-workflow-contracts/tasks.md#3-documentation-and-lifecycle-contracts-m3-l1-l2). The operator guide covers immutable implementation task evidence, post-run OpenSpec reconciliation, environment setup, and current role-based model selection. An offline supervised fixture verified the documented mapping, stale evidence blocking, and reconciliation. The full 146-test suite, both scope matrices, effective OpenCode 1.19.6 configuration checks, and strict OpenSpec validation passed.

- [x] [SDLC plan contract enforcement](../openspec/changes/archive/2026-12-23-fix-foundational-workflow-contracts/tasks.md#4-sdlc-plan-contract-enforcement-m4). The [follow-up review](../openspec/changes/archive/2026-12-23-fix-foundational-workflow-contracts/review-astra-foundation-followup.md) confirmed M4 at `412c5b6`. New supervised SDLC runs must carry the original diff and integrated revision from Integration to Code Reviewer. Previously saved plans retain their original contracts. All 149 offline tests, all 32 scope and planning mode combinations, strict OpenSpec validation, and Git diff checks passed.

- [x] [Fail-closed workflow classification](../openspec/changes/archive/2026-12-23-fix-foundational-workflow-contracts/tasks.md#5-fail-closed-workflow-classification-m4). The [Stage 4 review](../openspec/changes/archive/2026-12-23-fix-foundational-workflow-contracts/review-astra-stage4.md) reproduced both reviewer identity bypasses at `1af3764`. New runs reject missing or inconsistent Code Review stages and conflicting workflow declarations before persistence. Independent probes rejected both bypasses, the original M4 variants, and generic relabeling. A run created with `412c5b6` completed revision-only Integration and direct-file review without rewriting its persisted plan. All 155 offline tests, all 32 planning combinations, strict OpenSpec validation, and the scoped Git diff checks passed.

#### Follow-up work

- [ ] Run an end-to-end supervised OpenCode workflow with a real LLM provider (milestone 8).
  - [x] E2E preflight and implementation readiness.
  - [x] Isolated test repository and environment preparation.
  - [ ] Live supervised SDLC execution.
  - [x] Cross-process resume verification of persisted state and Backend readiness.
  - [ ] Final product and execution integrity verification.
  - [ ] E2E report and identified limitations.

  Stage 1 and Stage 2 reached **READY WITH LIMITATIONS**. The original run
  `0ea8e7be64d84bb086e7f9c9bccc461c` recorded Requirements attempt
  `51229d47cade4b7fa591cd70c58fcb3c` as failed. In the live
  environment, `OPENCODE_DISABLE_DEFAULT_PLUGINS=true` prevented OpenAI
  registration and caused model lookup to fail. The live resume script now
  unsets the flag, including when inherited. A direct OpenCode diagnostic
  returned `OK` on `openai/gpt-6.2-sol` with variant `medium`.

  Replacement run `3a9d015ba762468c86561f2320d6f844` started with
  12 pending stages and five skipped stages. Requirements attempt
  `7762cb5a212e4c57a137615206692678` succeeded on
  `openai/gpt-6.2-sol` with variant `medium`. The three published
  Requirements artifacts matched their saved paths and hashes.

  The independent resume check verified persisted state and Backend readiness.
  A later Backend advance verified cross-process execution continuation.
  Live OpenAI execution with OAuth configured and live DeepSeek execution
  were verified. Backend Implementation and Testing succeeded. Integration
  published the authoritative diff, which matched the independent Git diff.
  The live controlled publisher validated the OpenAI reviewer response and
  published both original review artifacts.

  Product Code Review failed with two blocking P2 findings covering SQLite
  schema compatibility and handling of deeply nested JSON. The deterministic
  Quality Gate ran and recorded a failed attempt with CLI exit code 1 because
  the review result was false. It published no positive evidence. Release and
  Release Approval remain pending. The E2E is blocked by the product result.

  The recorded run remains historical test evidence. After the supervised
  lifecycle and worker boundary are verified, run a fresh real-provider E2E
  from Requirements with new approvals and artifacts.

  F-E2E-01 (approval feedback propagation) and F-E2E-02 (planner handoff
  ownership) remain deferred. Canonical OpenSpec lifecycle integration
  remains unverified.

- [ ] [Supervised retries and feedback loops](../openspec/changes/add-supervised-retries-and-feedback-loops/proposal.md). Human architecture approval granted for Revision 4. Architecture complete with all 18 implementation tasks open.
  - [ ] Validate scoped plan admission and derive authority from the current canonical SQLite schema.
    Stage 1 acceptance requires independent review of SQLite WAL recovery and both paired acceptance scenarios.
  - [ ] Qualify restricted workers and seal attempt-specific production evidence.
    Worker isolation qualification is mandatory before live dispatch.
  - [ ] Add effect holds, bounded technical retry and explicit recovery.
  - [ ] Validate complete QA and review results and expose read-only remediation eligibility.
  - [ ] Authorize remediation atomically, check the full owned delta, and require fresh candidate evidence through Release Approval.
  - [ ] Add operator CLI inspection, authorization and resolution.
  - [ ] Verify the current lifecycle with deterministic offline fixtures.

  The design addresses F-E2E-03 through trusted bindings and the original
  artifact index. Integration retains ownership of the authoritative diff.

#### Deferred work

- [ ] Deferred execution hardening (M3). Add bounded subprocess output handling and resource limits before enabling unattended or concurrent agent execution. Preserve structured OpenCode execution errors, including error type and reference when supplied, in sanitized adapter evidence.
- [ ] [Herdr execution adapter](../openspec/changes/add-herdr-execution-adapter/proposal.md).
- [ ] Parallel SDLC execution and Git worktree isolation.

## Remaining

9. Quality gates and CI/CD.
10. Harness observability and LLM cost tracking.

## Future directions

- **Harness Core extraction.** Extract shared execution, artifact, run state,
  and approval infrastructure from the SDLC workflow.
- **Content Harness.** Define a specialized workflow for content production.
- **Agent Development Harness.** Define a specialized workflow for agent
  development, evaluation, and optimization.

These directions are roadmap items for future planning. See the separate
[Learning Platform product roadmap](../docs/learning-platform-roadmap.md)
for the two milestones carried forward to the future product repository.

## Architectural requirements

- Keep the harness independent of agents and model providers.
- Use OpenSpec as the shared source of requirements.
- Support interchangeable OpenCode and Herdr execution modes.
- Keep UX/UI design and design review independent.
- Give agents direct access to original artifacts so requirements, decisions, and design details survive handoffs.
- Use isolated Git worktrees for parallel source changes.
- Use the [documented role-based model selection](README.md#model-routing). Complexity-based selection remains future work.
- Require human approval for significant decisions.

## Maintaining this roadmap

Work on one milestone at a time. Implement it in tested increments and update this roadmap and the related OpenSpec tasks as work is verified. After each completed milestone, suggest a Conventional Commit message and leave the commit to the maintainer.
