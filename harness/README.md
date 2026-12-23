# Development harness

Use Python 3.12 from the repository root to preview the SDLC plan.

```sh
python3 -m harness plan --mode opencode
python3 -m harness plan --mode herdr --frontend --backend --ui-design --security-sensitive
```

| Flag | Stages enabled |
| --- | --- |
| `--frontend` | Frontend implementation. Use this on its own for frontend work without UI design changes. |
| `--backend` | Backend implementation. |
| `--ui-design` | UX/UI design and approval, frontend implementation, and design review. |
| `--security-sensitive` | Security review. |

Without scope flags, the plan includes the shared SDLC stages and uses the source baseline as the candidate for integration and verification. Every run includes requirements and architecture approval. Release approval follows candidate verification.

Both modes show the ordered stages, execution groups, skipped stages with reasons, and human approval gates. OpenCode groups contain one stage each. In Herdr, stages within a group can run together once earlier groups finish. Herdr schedules at most one source-modifying stage per group until worktree isolation is available.

The command produces a plan only. It performs no agent or model calls, integration, tests, reviews, releases, or approval decisions.

## Save and inspect execution state

Use `RunStore` from Python on WSL or another POSIX system with a local filesystem. Give each run an explicit project root and a sequential plan. Open the same root and run ID to inspect progress from a later process.

```python
from pathlib import Path

from harness.planning import build_plan
from harness.run_state import RunStore
from harness.workflow import load_workflow

store = RunStore(Path("/path/to/project"))
run = store.create(
    build_plan(load_workflow(), "opencode", {"backend"}),
    artifact_mapping={"proposal": {"kind": "files", "paths": ["docs/proposal.md"]}},
    change_refs=("openspec/changes/my-change",),
)
print(run.id, store.inspect(run.id).stages)
```

The store saves runs in `.harness/runs.sqlite3`. Keep `.harness/` ignored in each target project and restrict access to the owner. A shared project lock covers mutations across run IDs. Inspection reads committed state without taking that lock. The store preserves the plan and mapping for later execution.

An `in_progress` stage has no final outcome. If the original process ended, this state blocks new attempts in every run for the same project. Check that the previous work has stopped before calling `resolve_interrupted`. Supply the run, stage, and attempt IDs, the operator name, and `prior_work_stopped=True`. To complete the attempt, pass `evidence={"artifacts": ...}` with verified evidence for all its declared outputs. The store compares the evidence with current files or revisions and rechecks the saved inputs. For a deterministic gate, inspect the saved `gate_pass` and use its `artifacts` as the recovery evidence. If no trusted pass was saved, pass `stop_run=True` to end the run. Neither inspection nor resolution dispatches work.

The store reports unreadable, corrupt, or unsupported state with the database path. Keep the database and any sidecar files together for recovery. The runner uses state format 2. Use a version 1 build to inspect or resolve older runs before starting a new run with format 2.

## Advance a supervised OpenCode run

Run these commands from the harness repository. Set `PROJECT` to the absolute path of one trusted project with OpenCode configured. Write `artifact-map.json` in that project. The following mapping covers requirements and its approval gate. Each path is relative to the target project root.

```json
{
  "change-request": {"kind": "files", "paths": ["request.md"]},
  "proposal": {"kind": "files", "paths": ["docs/proposal.md"]},
  "specifications": {"kind": "files", "paths": ["docs/specification.md"]},
  "acceptance-criteria": {"kind": "files", "paths": ["docs/acceptance-criteria.md"]},
  "requirements-decision": {"kind": "files", "paths": ["records/requirements-decision.json"]}
}
```

```sh
PROJECT=/path/to/project
RUN_ID=$(python3 -m harness run create --project-root "$PROJECT" --artifact-map "$PROJECT/artifact-map.json")
python3 -m harness run inspect --project-root "$PROJECT" "$RUN_ID"
python3 -m harness run advance --project-root "$PROJECT" "$RUN_ID" --timeout 120
```

Create saves the sequential plan and its bindings. Use the same scope flags as `plan` and repeat `--change-ref` to pass selected OpenSpec references to agents. A binding can point to several files. Missing or changed evidence blocks stages that need it. A successful agent call completes its stage only after the required outputs are verified. Inspect returns the saved status and evidence, including recorded backend results.

Each `advance` runs at most one stage and prints a JSON outcome. `completed` and `run_complete` return exit code `0`. Other outcomes return `1`. The example's next advance stops at `requirements-approval` with `waiting_approval` and shows the original evidence to review. Failures and timeouts stop the run from progressing. Interrupted attempts need the operator check described above before any run for that project can dispatch again.

For an OpenCode agent stage, `--timeout` must be greater than zero and at most 86,400 seconds. An out-of-range value returns `blocked` before saving an attempt or launching a process. Advance the same run explicitly with a supported value.

### Review and decide a gate

Read the original files or Git revisions listed in the gate inspection. Copy its `review_id` after reviewing that evidence. Run `approve` or `reject` with that ID.

```sh
python3 -m harness run inspect --project-root "$PROJECT" "$RUN_ID" --gate requirements-approval
python3 -m harness run approve --project-root "$PROJECT" "$RUN_ID" requirements-approval --review-id "$REVIEW_ID"
```

Both decision commands verify the review ID against the current evidence and save the decision, local OS user, and time in SQLite. After approval, run `advance` separately to start the next stage. Rejection blocks the run. When a write operation detects stale approval evidence, the invalidation persists after the original evidence is restored. Inspect the gate and record a fresh decision against valid evidence before dependent work starts. Decision history preserves the earlier decisions and invalidations. Use a new run for revised work after a dependent has started.

Map approval outputs such as `requirements-decision` to project-owned JSON receipt paths. Use a new receipt path for each run that shares the project. SQLite records the pending decision before receipt publication, then makes it effective once all receipts match. If publication or the final commit is interrupted, inspect the gate for its pending decision and repeat `approve` as the same local user with the same review ID. This rechecks the evidence, reuses matching receipts, and publishes missing receipts. If a receipt conflicts, move it to a different path before retrying. Keep receipt paths Git-ignored when they are written after integration.

Release approval covers the verified candidate, release notes, integrated commit, and quality gate evidence. Inspection, approval, and final completion check the clean checkout and the original quality reports. Create a new run if the saved release approval lacks revision or quality evidence.

Deterministic gates require an explicit `--check` selection on the advance that reaches them. The built-in handlers use these bindings and evidence.

- `--check integration` verifies a clean Git checkout and records it as `integrated-revision`. Bind it and `source-baseline` as `{"kind": "revision"}`. Without implementation in scope, the checkout must equal the baseline. With implementation in scope, commit each applicable stage's declared source and test files before advancing. The candidate must descend from the baseline and contain the recorded file contents. Keep supplementary reports in project-owned Git-ignored paths. QA, reviews, and release use the verified commit.
- For new plans, bind `code-review-diff` as `{"kind": "files", "paths": ["records/code-review.diff"]}`. Choose a fresh, project-owned Git-ignored path for each run. Integration records the full baseline and candidate commit IDs and their tree diff in this file. Code review receives the original file and the integrated revision. Saved plans that declare only the revision keep that integration contract.
- `--check quality-gate` checks `test-results`, `code-review-result`, and any applicable `design-review-result` and `security-review-result`. Give each report its own JSON file. It must contain the `artifact_id`, producer `stage_id`, saved `attempt_id`, full integrated commit ID as `revision`, and a boolean `passed`. All reports must confirm a pass. Bind `quality-gate-evidence` to a separate output file. If evidence changes after a gate passes, recorded invalidation blocks dependent stages and run completion even after the original bytes are restored.

Generated outputs must be new or have different content from the start of the attempt. For a file output that hands off an existing original document, set `"reuse_original": true` in its file binding. The runner verifies that the saved paths and bytes of that original match at completion and recovery. Independent reports require new attempt evidence.

Older gate results and interrupted attempts may lack the starting output snapshot. The runner preserves their records and requires a new run for work that depends on such a gate. An operator can still stop an interrupted run.

Supervised QA requests include a `json_reports` entry with the report path and JSON template. QA writes its mapped outputs and copies the supplied identity fields into the report.

For new supervised runs, the code, design, and security reviewers use read-only tools. Each reviewer returns a single JSON object keyed by the two artifact IDs in the prompt's `review_response` template. The findings value is Markdown. The result uses the supplied identity fields and a boolean `passed`. Bind each ID to one fresh, project-relative, Git-ignored file owned by that stage. Harness validates both values and both bindings before writing either file. A `false` review records the findings and result and fails the quality gate.

If publication is interrupted, use the `review_publication` artifacts from the saved attempt as recovery evidence. Harness records this evidence after verifying both files. If the record is absent, stop the interrupted run. Use fresh output paths when creating a replacement run.

Existing runs keep the output contract in their saved plan. To use the reviewer response contract, create a fresh run from the current workflow with `python3 -m harness run create` and a mapping for the new output files.

## Run one prompt from Python

From the repository root, with OpenCode 1.19.6 installed and its provider
configured, run a single prompt using the standalone adapter:

```python
from pathlib import Path

from harness.execution import ExecutionRequest, ExecutionStatus
from harness.opencode import OpenCodeAdapter

request = ExecutionRequest(
    role="architect",
    prompt="Summarize the architecture described in harness/README.md.",
    cwd=Path.cwd(),
    timeout_seconds=60,
    model=None,  # Use the configured default, or supply "provider/model".
)
result = OpenCodeAdapter().execute(request)
print(f"{result.status.value} in {result.duration_seconds:.2f}s")
if result.session_id is not None:
    print(f"Session: {result.session_id}")
if result.text:
    print(result.text)
if result.status is not ExecutionStatus.SUCCESS:
    print(result.diagnostics)
```

The adapter resolves `opencode` from `PATH` by default; pass an explicit path
as `OpenCodeAdapter(executable=Path("/path/to/opencode"))` when needed. Use the
qualified version and launcher behavior described below. Role preflight and
execution use the same workspace, executable, and environment (including
configuration overrides). Keep those configuration sources stable during the
request. The adapter uses OpenCode's normal non-interactive permission behavior.

Use the adapter only with a trusted executable, workspace configuration,
and inherited environment. OpenCode runs with the caller's privileges and
may load workspace plugins. Untrusted repositories require a separate sandbox.

In 1.19.6, `session_id` is available when the emitted records agree on one
session. `actual_model`, `token_usage`, and `cost` are `None`. The request's
`model` selects an override; it does not identify what actually ran. Per-step
counters are not complete attempt totals, and the cost number is not a
currency-qualified billing amount. The shared result keeps these fields for
backends with sufficient evidence; additional OpenCode metadata sources are
deferred to the observability milestone.

The OpenCode adapter accepts timeouts greater than zero and up to 86,400 seconds
(24 hours). One monotonic deadline covers both CLI commands. A result received
at or after the deadline is a timeout even if the process exited successfully.
Temporary files preserve captured stdout and stderr, including when both
streams close before the child exits. On timeout the adapter kills and reaps
the direct child if it is active. Cleanup can extend the reported duration
beyond the budget.

Launch failures identify a process that could not be started. After execution
starts, a failure can leave prompt delivery and side effects uncertain.
Descendants or remote work may continue after a timeout. The adapter leaves
retry decisions to the caller, who needs to account for any side effects.

Captured output can consume unbounded temporary storage and memory. Bounded
output capture and resource limits are required before unattended or concurrent
agent execution.

## OpenCode CLI qualification

The offline probes used OpenCode **1.19.6**. Python found `opencode` in the
nvm Node 24.24.0 `bin` directory; its resolved target was the npm package's
`opencode-ai/bin/opencode.exe`, a Linux ELF executable despite the suffix.
From the repository root, using the same executable and environment with `PWD`
removed and neither probe using `--pure`, `agent list` reported `architect (all)`.
`run --help` listed `--agent`, `--format`, and `--model`. With empty piped stdin,
`run --agent architect --format json` exited 1 with `You must provide a message
or a command`. No prompt was submitted.

The v1.19.6 [list](https://github.com/anomalyco/opencode/blob/v1.19.6/packages/opencode/src/cli/cmd/agent.ts)
and [local run](https://github.com/anomalyco/opencode/blob/v1.19.6/packages/opencode/src/cli/cmd/run.ts)
commands use the same [project instance loader](https://github.com/anomalyco/opencode/blob/v1.19.6/packages/opencode/src/cli/effect-cmd.ts)
at `process.cwd()` (local `run` without `--dir` or `--attach`) and the same
[configuration-backed agent service](https://github.com/anomalyco/opencode/blob/v1.19.6/packages/opencode/src/agent/agent.ts).
The empty-input probe verifies the stdin path; configuration parity follows
from the source. The JSON Lines stream identifies the attempt's session via
`sessionID`, but omits the assistant message records that identify the actual
model. `step_finish` records carry per-step tokens and a cost number, not
attempt totals or a currency. The [usage calculation](https://github.com/anomalyco/opencode/blob/v1.19.6/packages/opencode/src/session/session.ts#L340)
can substitute zero for missing counts and can express Copilot cost in a
different unit, so those fields alone do not establish complete usage or a
monetary total.

Recognized event payloads are checked against the [OpenCode 1.19.6 SDK types](https://github.com/anomalyco/opencode/blob/v1.19.6/packages/sdk/js/src/v2/gen/types.gen.ts#L366-L555).
Malformed recognized events cannot contribute response text or session metadata.

## Workflow definition

[`workflows/sdlc.json`](workflows/sdlc.json) defines the DAG, using role identifiers from [`roles/`](roles/). Stage order in the definition breaks ties between ready stages.

- `applies_when_any` lists the scope flags that enable the stage. An empty list enables it in every plan.
- `dependencies` lists mandatory prerequisites. `conditional_dependencies` maps a prerequisite to the artifacts required when that prerequisite is in scope. Its inputs can come from the named prerequisite or `external_artifacts`.
- `required_artifacts` lists inputs that always apply to the stage. Each input must be supplied by a direct dependency or declared as an external artifact. Artifact identifiers refer to original sources. For example, `api-contracts` points to the relevant originals or records that no API contract applies.
- `outputs` names artifacts produced by the stage. Integration identifies the revision containing all applicable implementation work. QA and reviews use that revision, and the quality gate requires their applicable results before release verification.
- `modifies_source` identifies stages that modify the shared source tree. `type` is `agent`, `approval`, or `deterministic_gate`.

Run the tests from the repository root.

```sh
python3 -m unittest discover -v
```
