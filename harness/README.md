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

Without scope flags, the plan includes the shared SDLC stages and uses the source baseline as the candidate for integration and verification. Requirements and architecture approval checkpoints are included in every plan so a human can record approval or determine that approval is inapplicable for an insignificant change. Release approval follows candidate verification.

Both modes show the ordered stages, execution groups, skipped stages with reasons, and human approval gates. OpenCode groups contain one stage each. In Herdr, stages within a group can run together once earlier groups finish. Herdr schedules at most one source-modifying stage per group until worktree isolation is available.

The command produces a plan only. It performs no agent or model calls, integration, tests, reviews, releases, or approval decisions.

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
