# ai-harness operator guide

## Environment setup

Run Harness inside Ubuntu on WSL2, with the checkout and target project
on a local Linux filesystem. Run `python3 -m harness` from the checkout root.
The run store uses POSIX file locks and SQLite. Keep active run state on the
Linux filesystem, outside Windows-mounted and network filesystems. Check the
distribution and its WSL mode with `wsl -l -v` from Windows PowerShell.
See [Microsoft's WSL installation instructions](https://learn.microsoft.com/en-us/windows/wsl/install).

| Component | Requirement or supported baseline | Verified setup |
| --- | --- | --- |
| WSL and Ubuntu | WSL2 with Ubuntu 24.04 LTS for this setup. The run store requires a POSIX local filesystem. | WSL2, Ubuntu 24.04.3 LTS, kernel 6.6.87.2-microsoft-standard-WSL2, ext4 |
| Python | Use Python 3.12. The harness and offline unit tests use the standard library. | 3.12.3 |
| Git | Git on the Linux `PATH` for checkout, integration, and offline fixtures. The minimum Git version has not been qualified. | 2.43.0 |
| Node.js and npm | The OpenSpec 2.4.1 package declares Node.js 22.20.0 or newer. Reproduce the verified two-CLI setup with Node.js 24.24.0. | Node.js 24.24.0, npm 11.21.3 |
| OpenSpec | Use the verified CLI for the existing repository's OpenSpec artifacts. | 2.4.1 |
| OpenCode | Use the qualified version for supervised execution and effective configuration tests. | 1.19.6 |

Install Ubuntu's `python3` and `git` packages if needed. Install Linux
Node.js 24.24.0 with a version manager such as [nvm](https://github.com/nvm-sh/nvm),
then select it in the WSL shell. This npm command targets the verified
package versions and installs them into the selected Node directory.

```sh
node_prefix=$(dirname "$(dirname "$(command -v node)")")
npm install --global --prefix "$node_prefix" @fission-ai/openspec@2.4.1 opencode-ai@1.19.6
```

The published packages and versions match the verified local setup.
Installation needs package registry access. The checkout already contains
the OpenSpec project files. See the [OpenSpec installation documentation](https://github.com/Fission-AI/OpenSpec#quick-start)
and [OpenCode installation documentation](https://opencode.ai/docs/).

### CLI discovery in WSL

Set `PATH` in the shell or launcher that actually starts the harness.
Non-interactive shells can skip nvm initialization. For the default nvm
layout, prepend the installed Node directory before any Windows CLI paths.
Adjust the path if Node was installed elsewhere.

```sh
export PATH="$HOME/.nvm/versions/node/v24.24.0/bin:$PATH"
for tool in python3 git node npm openspec opencode; do
    command -v "$tool" || break
done
python3 --version
git --version
node --version
npm --version
openspec --version
opencode --version
lsb_release -ds
uname -r
findmnt -no FSTYPE -T .
```

Check discovery and versions in the same environment used by a scheduled
job or supervisor. The supervised CLI discovers `opencode` on that
process's `PATH`. The standalone Python adapter also accepts an explicit
executable path. See [OpenCode CLI qualification](#opencode-cli-qualification).

### Provider authentication

In a private interactive WSL terminal, run `opencode auth login`. Select
OpenAI and complete an offered sign-in method for the account that has
access to the configured models. Run it again, select DeepSeek, and enter
the DeepSeek API key at the credential prompt. OpenCode manages the local
credentials for that Linux user. Run the supervisor as that user with the
same home and user data configuration so it can find the saved credentials.
Keep credentials out of repository files, command arguments, prompts, and
logs. See the [OpenCode provider setup guide](https://opencode.ai/docs/providers/).

The commands in [offline verification](#offline-verification) require no
provider credentials. Provider sign-in and remote model entitlement need
separate live verification.

## Preview the SDLC plan

From the repository root, run either planning mode.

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

### Implementation task lifecycle

1. Before `run create`, choose a unique, project-relative, Git-ignored path
   for the run's plan snapshot. The operator owns the artifact mapping.
   Add the following entry to the mapping used at creation, replacing
   `my-change-run-01` with a unique directory for this run.

   ```json
   {
     "implementation-tasks": {
       "kind": "files",
       "paths": ["records/plans/my-change-run-01/implementation-tasks.md"]
     }
   }
   ```

   Use a fresh path separate from `openspec/changes/my-change/tasks.md`.
   Keep the path outside the reserved `.harness/` state directory and
   distinct from protected inputs and other outputs, including aliases.
   Verify the ignore rule with `git check-ignore` from the target project.
   Create the parent directory if needed and leave the snapshot file absent
   before planning. This binding is a generated output.

2. After the applicable approvals, the planner writes the plan to the path
   supplied in `expected_file_outputs`. It includes task IDs, direct links
   to original artifacts, dependencies, and verification steps. On
   successful planning the run records its output paths and content hashes.
   Preserve the path and bytes, including checkboxes and line endings.
   Implementation, integration, and QA use this original evidence. Missing
   or changed evidence blocks dependent stages that require it.

3. While the run is active, use `run inspect` to read stage statuses,
   attempt IDs, and recorded evidence. Developers record task outcomes in
   the mapped implementation check results. QA records coverage and
   blockers in the mapped test results and defect reports. Keep both the
   snapshot and the OpenSpec task checkboxes unchanged during the run.
   Requirements or plan changes follow the existing invalidation,
   approval, and revalidation rules. Use a fresh run and binding when
   revised evidence is needed after dependent work has started.

4. Reconcile after `run advance` returns `run_complete` or after the
   operator ends work on the run and confirms that no attempt is active.
   Resolve interrupted attempts under the existing recovery procedure.
   Compare task IDs with the recorded attempt outcomes, integrated revision,
   and applicable test, review, and gate evidence. Mark only tasks whose
   acceptance criteria and applicable gates are verified. Update the
   separate OpenSpec `tasks.md` before any archive action. Keep the original
   snapshot and saved run evidence intact.

Saved runs keep their recorded mappings. If a saved run mapped `tasks.md`
as `implementation-tasks`, or independently recorded it as evidence under
another binding, preserve that path and its bytes too. Reconcile progress
in a separate editable tracker. Create a fresh run with distinct bindings
for revised work. Defer any archive that would move an original still
bound to a saved run. A `--change-ref` supplies a reference in the prompt.
File evidence comes from the artifact mapping.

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
- For new plans, bind `code-review-diff` as `{"kind": "files", "paths": ["records/code-review.diff"]}`. Choose a fresh, project-owned Git-ignored path for each run. Integration records the full baseline and candidate commit IDs and their tree diff in this file. Code review receives the original file and the integrated revision. New runs using the SDLC Code Reviewer must declare both sides of this handoff, including when created through the Python API. Previously saved plans that declare only the revision keep that integration contract. The shipped workflow declares `workflow_contract: sdlc`. A plan with that declaration or reserved SDLC review and gate identifiers requires an active `code-review` stage with the `code-reviewer` role. A generic declaration cannot override those identifiers.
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
    model=None,  # Let OpenCode select the model for the role.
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

## Model routing

For supervised advances, the saved workflow stage supplies a role and the
adapter passes it to OpenCode as `--agent`. The checked-in
[OpenCode configuration](../opencode.jsonc) sets `deepseek/deepseek-flash`
as the project-wide default and configures each workflow role as follows.

| Role | Model | Configured variant |
| --- | --- | --- |
| `product-analyst` | `openai/gpt-6.2-sol` | `medium` |
| `ux-ui-designer` | `openai/gpt-6.3-astra` | `high` |
| `architect` | `openai/gpt-6.2-sol` | `high` |
| `planner` | `openai/gpt-6.2-sol` | `medium` |
| `frontend-developer` | `deepseek/deepseek-flash` | |
| `backend-developer` | `deepseek/deepseek-flash` | |
| `qa-engineer` | `deepseek/deepseek-flash` | |
| `code-reviewer` | `openai/gpt-6.2-sol` | `high` |
| `design-reviewer` | `openai/gpt-6.2-sol` | `medium` |
| `security-reviewer` | `openai/gpt-6.3-astra` | `high` |
| `release-engineer` | `deepseek/deepseek-flash` | |

Variants are provider-specific reasoning settings. The four DeepSeek
roles leave the variant unset and use OpenCode's behavior for that model.
These are configured selections. Model availability and supported
variants depend on the connected provider and account.

- For supervised runs, change the selected role's `model` or `variant` in
  the trusted target project's effective OpenCode configuration. The
  top-level model is a default and changing it alone leaves explicit role
  selections in place. Set the intended configuration before execution
  and keep it stable during the run.
- For one standalone Python request, set `ExecutionRequest.model` to a
  `provider/model` ID. The adapter forwards it as `--model`. With `None`,
  OpenCode resolves the role and defaults from its effective configuration.
  The Python request has no separate variant field.
- For direct OpenCode use outside the harness, `opencode run` accepts
  `--model` and `--variant`. See the [OpenCode model documentation](https://opencode.ai/docs/models/)
  and [OpenCode 1.19.6 run command](https://github.com/anomalyco/opencode/blob/v1.19.6/packages/opencode/src/cli/cmd/run.ts).

The supervised `run advance` CLI has no per-stage model or variant flag.
The workflow has no complexity classification or automatic escalation.
Tasks of different complexity assigned to the same role use the same
configured selection. Complexity-based routing remains a roadmap item.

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

## Offline verification

From the repository root, with the verified Linux CLIs on `PATH`, run:

```sh
OPENSPEC_TELEMETRY=0 openspec list --json
OPENSPEC_TELEMETRY=0 openspec validate --all --strict --no-interactive
python3 -m unittest discover -v
```

The suite uses fixtures for agent execution. Its effective reviewer
configuration test uses `opencode agent list` in an isolated temporary
project. It disables model catalog fetching, auto-updates, and default
plugins, and submits no prompt. It skips when the qualified Linux
OpenCode version is unavailable. Check the test output for a skip when
qualifying a workstation.
