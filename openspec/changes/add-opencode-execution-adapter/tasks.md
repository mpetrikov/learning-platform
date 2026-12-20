# Tasks

Use the [agent-execution specification](specs/agent-execution/spec.md) for acceptance criteria and the [design](design.md) for the CLI and result contracts.

## 1. Shared execution contract

- [x] 1.1 Add the typed request, result, statuses, and adapter protocol in `harness/execution.py`. Verify in `unittest` that a fake backend can return a duration and independently present or absent session ID, actual model, token usage, and cost without importing OpenCode.

## 2. OpenCode invocation and outcomes

- [x] 2.1 Qualify the CLI selected by the harness from Python in the target workspace. Record `opencode --version` and the launcher; check `opencode run --help`, run `opencode agent list` for a project role, and confirm empty piped stdin produces a missing-message rejection with the execution flags. Use matching configuration inputs and mode for both probes, never `--pure` on just one path. Check the version-tagged source to verify equivalent configuration resolution and which event fields can substantiate attempt metadata; the missing-message rejection alone is not proof of parity. Record the supported behavior for fixtures and documentation without sending a prompt or calling a model.
- [x] 2.2 Implement request validation, runnable-role preflight, and direct CLI invocation in `harness/opencode.py`. Mock both commands to verify the same executable, workspace, child environment (including stale `PWD` removal and preserved configuration overrides), and configuration-affecting options. Test that invalid input, a missing or subagent-only role, an unrecognized listing, or a known configuration mismatch prevents prompt launch. Also test byte-for-byte multiline Unicode stdin, explicit and omitted model overrides, and no permission auto-approval flags.
- [x] 2.3 Normalize JSON Lines and diagnostics into the shared result. Add mocked subprocess tests for ordered text, interleaved and unknown events, tool-only success, unusable and malformed output, nonzero exit, a top-level error with zero exit, and the role fallback warning.
- [x] 2.4 Extract an unambiguous session ID from verified OpenCode 1.19.6 execution records, including on failures. Test missing and conflicting session IDs, a requested model without actual model evidence, and `None` for usage and cost despite zero or nonzero per-step counters or cumulative session data. Verify that optional metadata alone cannot change the outcome. Use version-based fixtures without calling a model; defer additional sources to the observability milestone.
- [x] 2.5 Measure elapsed time and apply one monotonic deadline across both commands. With mocked subprocesses and deterministic time, verify durations on early rejection, launch failure, success, and timeout; test remaining budgets, timeout during either command, no prompt launch after budget exhaustion, and partial byte output with an incomplete final record. Assert that a timeout yields no guarantee of descendant or remote cancellation and never causes a second execution attempt.
- [x] 2.6 Document a standalone Python usage example, the tested CLI version and launcher, configuration parity, metadata availability and cost semantics, and timeout cleanup and retry limits in `harness/README.md`. Verify the example against the importable API and the request and result fields exercised in the mocked tests.

## 3. Integration verification

- [x] 3.1 Run `python3 -m unittest discover -v` from the repository root, confirm all adapter tests mock OpenCode and both planning modes remain execution-free, and mark only the OpenCode execution adapter milestone complete in `harness/ROADMAP.md` after the suite and CLI checks pass.

## 4. Independent review corrections

- [x] 4.1 Check the shared deadline after execution returns and preserve captured stdout and stderr across child stream closure. Verify the timeout outcome with a deterministic clock and the capture and reaping behavior with a local Python helper.
- [x] 4.2 Reject timeouts outside the documented range and distinguish failures to start the process from failures during execution. Test extreme inputs, cleanup, uncertainty diagnostics, and single-attempt behavior.
- [x] 4.3 Validate recognized OpenCode 1.19.6 event payloads before using them and extract direct string error messages. Test malformed events mixed with valid text, session evidence, and unknown event compatibility.
- [x] 4.4 Document the trust boundary and record bounded output handling and resource limits as prerequisites for unattended or concurrent execution.
- [x] 4.5 Run the full offline suite, strict OpenSpec validation, and Git working-tree checks.
