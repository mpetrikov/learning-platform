# Proposal

## Why

The harness can plan SDLC stages and assign agent roles, but it cannot yet run a prompt. The next roadmap milestone needs a way to execute one prompt through OpenCode and a shared contract that the later Herdr adapter can implement.

## What Changes

- Add a backend-neutral Python interface for one prompt execution, with an explicit agent role, optional model override, working directory, and timeout. Every result includes elapsed duration and may include a session ID, actual model, token usage, and cost when supported by backend data. Unavailable metadata is omitted.
- Add an OpenCode implementation that checks agent availability under the same effective configuration used to run the prompt and converts CLI responses, timeouts, and failures into the shared result type. A timeout does not establish that descendant processes or remote work have stopped and must not by itself trigger an automatic retry.
- Verify the CLI contract against the installed OpenCode 1.x version and cover execution behavior with mocked tests and an offline Python subprocess. The tests make no LLM requests.
- Keep the existing plan command execution-free. Defer the Herdr implementation, persistent execution state, the observability subsystem, and workflow orchestration, including scheduling, runtime gates, and retries.
- Require bounded output handling and resource limits before unattended or concurrent agent execution. Track that hardening separately from this adapter.

## Capabilities

### New Capabilities

- `agent-execution`: Execute a single agent prompt through a common adapter contract, initially backed by the OpenCode CLI.

### Modified Capabilities

## Impact

Adds an importable API under `harness/` and offline tests under `harness/tests/`. Live execution requires an installed OpenCode CLI and working project/provider configuration; role prompts and model defaults continue to come from `opencode.jsonc` and `harness/roles/`. No new Python dependency or change to the planning CLI is required.
