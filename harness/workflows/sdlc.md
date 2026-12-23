# Software Development Lifecycle

## Principles

- The workflow is independent of coding agents, LLM providers,  and orchestration tools.
- OpenSpec is the source of truth for requirements and changes.
- Agents communicate through shared artifacts, not conversation summaries.
- Every stage has explicit inputs, outputs and completion criteria.
- Independent tasks may be executed in parallel.

## Stages

| Stage | Role | Output |
|---|---|---|
| Requirements | Product Analyst | Proposal, specifications, acceptance criteria |
| UI/UX Design | Designer | UI specification, user flows, mockups |
| Architecture | Architect | Technical design, API contracts |
| Planning | Planner | Tasks, dependencies, artifact references |
| Implementation | Developers | Source code, unit tests |
| Testing | QA Engineer | Test results, defects |
| Code Review | Code Reviewer | Review findings |
| Design Review | Design Reviewer | Visual and UX findings |
| Security Review | Security Reviewer | Security findings |
| Release | Release Engineer | Verified release candidate |

## Artifact Handover

- Every implementation task must reference its original requirements.
- Frontend tasks must reference the original UI design artifacts.
- Backend and frontend tasks must reference relevant API contracts.
- Agents must read referenced artifacts before starting work.
- Summaries must not replace original source artifacts.
- Changes to approved artifacts require revalidation of dependent work.

### Supervised task handover

Before creating a run, the operator maps `implementation-tasks` to a fresh,
run-specific output path separate from the OpenSpec `tasks.md` tracker. After
applicable approvals, the planner publishes the snapshot at that path. Once
planning succeeds, the saved binding and recorded bytes are the original plan
for implementation, integration, and QA. Every stage preserves that evidence.

The run records stage and attempt outcomes. Developers and QA record task-level
results and blockers in their mapped verification reports. After the run
closes, the operator reconciles the separate OpenSpec task tracker against
verified outcomes before archiving. Preserve any task file independently bound
as evidence. Follow the existing approval and invalidation rules if the plan
or its inputs change. See the [operator procedure](../README.md#implementation-task-lifecycle).

## Approval Gates

- Requirements approval must complete before UX/UI design or architecture begins.
- UX/UI design and architecture may proceed in parallel when both are ready and their artifact dependencies allow it.
- Planning must wait for architecture approval and any applicable UX/UI approval. Significant requirements, UX, and architecture changes require human approval before implementation.
- An agent stage starts in a later execution group than any approval gate it depends on.
- Implementation cannot be considered complete until applicable
  quality gates have passed.
- Releases require human approval.

## Feedback Loops

- Implementation defects return to the Developer.
- Visual defects return to the Frontend Developer.
- Architecture defects return to the Architect.
- Requirement ambiguities return to the Product Analyst.
- Re-run affected checks after corrections.

## Execution Modes

### Single Agent

Execute stages sequentially, switching roles and models as needed.

### Multi-Agent

Execute independent stages and tasks in parallel.
Respect artifact dependencies and isolate concurrent code changes.

Both modes must produce equivalent required artifacts and pass
the same quality gates.

## Adaptability

- Apply only relevant stages for each change.
- UI design and design review are required for applicable UI changes.
- Security review is required for security-sensitive changes.
- Do not skip required stages without documenting the reason.

## Observability

Track model, agent role, execution time, token usage, estimated cost,
retries and quality gate results for each run.
