# OpenSpec review of add-opencode-execution-adapter

**Session ID:** ses_d6f4c2aecffe3hbtZvnPdEmp4x
**Created:** 12/20/2026, 3:47:14 AM
**Updated:** 12/20/2026, 4:02:17 AM

---

## User

Review the implementation of the add-opencode-execution-adapter
OpenSpec change against its approved specifications.

Focus on correctness, subprocess lifecycle, timeout handling,
error classification, security and missing edge cases.

Run relevant tests. Inspect new untracked files too.
Report findings by severity. Do not modify files. 

---

## Assistant

**Tool: skill**

---

## Assistant

**Tool: glob**

**Tool: glob**

**Tool: read**

**Tool: read**

---

## Assistant

I’ll compare the working-tree files with the approved change and inspect the tests. This session has no shell runner, so I can’t execute tests or use Git to confirm the full diff and untracked-file list.

**Tool: todowrite**

---

## Assistant

**Tool: read**

**Tool: read**

**Tool: read**

**Tool: read**

**Tool: read**

**Tool: glob**

---

## Assistant

**Tool: todowrite**

---

## Assistant

**Tool: read**

**Tool: read**

**Tool: read**

**Tool: read**

---

## Assistant

**Tool: read**

**Tool: read**

**Tool: grep**

**Tool: read**

---

## Assistant

**Tool: read**

**Tool: read**

**Tool: grep**

**Tool: glob**

---

## Assistant

**Tool: todowrite**

---

## Assistant

**Tool: todowrite**

---

## Assistant

# Code review: `add-opencode-execution-adapter`

**Gate result: BLOCKED — changes requested.**

The implementation follows most of the approved design and has a good separation between the backend-neutral execution contract and OpenCode-specific behavior. However, I found correctness issues involving timeout enforcement, subprocess output preservation, and response validation, along with security and test coverage gaps.

| Severity | Count |
|---|---:|
| Critical | 0 |
| High | 2 |
| Medium | 4 |
| Low | 2 |

**Verification limitation:** This session provides read-only filesystem inspection but no shell execution tool. I inspected the implementation and test files directly, including the new adapter and contract files, but could not independently run the tests, obtain `git status`, or verify the complete tracked/untracked diff. The findings below are based on static review, not reproduced test failures.

No files were modified.

---

## Review scope

I reviewed the original OpenSpec artifacts:

- `openspec/changes/add-opencode-execution-adapter/proposal.md`
- `openspec/changes/add-opencode-execution-adapter/design.md`
- `openspec/changes/add-opencode-execution-adapter/specs/agent-execution/spec.md`
- `openspec/changes/add-opencode-execution-adapter/tasks.md`

Implementation and supporting files inspected:

| File | Review scope |
|---|---|
| `harness/execution.py` | Shared API, types, result contract |
| `harness/opencode.py` | Validation, invocation, subprocess lifecycle, parsing, failures |
| `harness/tests/test_execution.py` | Backend-neutral contract tests |
| `harness/tests/test_opencode.py` | Adapter tests and mocked CLI behavior |
| `harness/README.md` | API documentation and CLI qualification |
| `harness/ROADMAP.md` | Milestone status |
| `harness/__main__.py`, `harness/planning.py` | Planning isolation |
| `harness/tests/test_workflow.py` | Planning regression coverage |

Repository HEAD reference observed: `ee39e665b69052f18baa525a8d19c6d3f4a2aefe`. This identifies the checked-out base reference, not a verified snapshot of the working-tree changes.

---

# High severity

## H1. Execution can return success after the shared deadline expires

**Location:** `harness/opencode.py:185–199, 233–245`

**Requirement:** Bounded execution and classified failures.

The adapter correctly calculates the remaining timeout before each subprocess invocation:

```python
remaining = remaining_budget()
if remaining <= 0:
    raise subprocess.TimeoutExpired(argv, request.timeout_seconds)
```

It also explicitly checks the deadline after preflight:

```python
if remaining_budget() <= 0:
    raise subprocess.TimeoutExpired(listing.args, request.timeout_seconds)
```

However, there is no equivalent check after prompt execution:

```python
completed = invoke(args, prompt)
```

The result is subsequently normalized without considering whether the shared deadline has expired.

`subprocess.run(timeout=...)` does not guarantee that the entire invocation finishes within the supplied wall-clock budget. Process creation, in particular, can consume time outside the communication timeout.

### Failure scenario

| Event | Monotonic time |
|---|---:|
| Adapter entry | 0.0 s |
| Preflight completes | 3.0 s |
| Remaining execution budget | 2.0 s |
| Execution returns valid output | 5.5 s |
| Adapter returns | `SUCCESS` |

Requested timeout: 5 seconds.

The adapter can therefore report success despite execution exceeding the shared deadline.

**Impact:** Callers cannot reliably use the result status to determine whether execution completed within the requested budget.

**Recommendation:** Check the monotonic deadline immediately after the execution runner returns, before classifying a completed response. Preserve available output, diagnostics, and session evidence when classifying a late completion as a timeout. Distinguish execution overrun from permitted post-timeout cleanup overhead.

Add a deterministic clock test where the runner returns a successful `CompletedProcess` after the deadline rather than raising `TimeoutExpired`.

**Owner:** Developer  
**Gate:** Blocking

---

## H2. Timeout can discard already captured response text and diagnostics

**Location:** `harness/opencode.py:193, 234–236`

**Requirement:** Deadline expires after some output.

The implementation relies entirely on the output attached to `subprocess.TimeoutExpired`:

```python
except subprocess.TimeoutExpired as exc:
    if prompt_started:
        return _normalize(
            exc.stdout, exc.stderr, None, request.role, diagnostics
        )
```

This handles the normal pipe-reading timeout path correctly, but there is another timeout path in Python 3.12 on Linux.

I inspected the installed standard library:

- `/usr/lib/python3.12/subprocess.py:2105–2147`
- `/usr/lib/python3.12/subprocess.py:2045`
- `/usr/lib/python3.12/subprocess.py:550–564`

After stdout and stderr reach EOF, `_communicate()` waits for process termination **before** joining and returning the previously collected output:

```python
self.wait(timeout=self._remaining_time(endtime))
```

If this wait times out, the resulting `TimeoutExpired` can lack the previously captured stdout and stderr.

### Failure scenario

1. The CLI emits a complete text event containing a session ID.
2. The CLI emits a diagnostic.
3. The CLI closes stdout and stderr.
4. The CLI remains alive performing cleanup or waiting on another resource.
5. The timeout expires during the final process wait.
6. Python kills and reaps the process, but the adapter receives no partial output.

The adapter reports `TIMEOUT`, but loses the response text, diagnostics, and session evidence.

The existing timeout test explicitly supplies output when constructing the exception, so it cannot detect this behavior.

**Impact:** Available execution evidence can be lost precisely when callers need it to assess potentially incomplete or side-effecting work.

**Recommendation:** Retain ownership of captured output independently of the final wait exception, using a narrowly scoped process runner if necessary. Preserve the existing direct-process kill-and-reap guarantee.

Add an offline subprocess lifecycle regression test using a local helper process that writes output, closes both streams, and remains alive beyond the timeout. This requires neither OpenCode nor a model request.

**Owner:** Developer; Architect if the approved subprocess strategy needs adjustment.  
**Gate:** Blocking

---

# Medium severity

## M1. Malformed known execution events can be accepted as successful

**Location:** `harness/opencode.py:63–81`

**Requirement:** Structured OpenCode results — unusable output on zero exit.

The parser validates that an event has a nonblank string `type`, but only validates a limited subset of payload structures.

For example, this event is accepted as usable:

```json
{
  "type": "text",
  "part": {
    "type": "tool",
    "text": "not an assistant text part"
  }
}
```

The text branch checks `part.text` but not the consistency of `part.type`:

```python
if not isinstance(part, dict) or not isinstance(text := part.get("text"), str):
    raise ValueError("Missing text")
```

Similarly, malformed known events such as:

```json
{"type":"tool_use","part":42}
```

are silently ignored if accompanied by an otherwise valid text event. They can also contribute session metadata.

The approved design distinguishes unknown **well-formed** events from malformed records. These cases are currently treated alike.

**Impact:** Corrupted or inconsistent output can become `SUCCESS`, and malformed records can influence session attribution.

**Recommendation:**

- Validate the minimum required structure and discriminator consistency for recognized event types.
- Continue tolerating unknown, well-formed event envelopes.
- Collect session evidence only from structurally valid recognized records.
- Add mixed-stream tests involving valid text and malformed known events.

Avoid overconstraining optional fields that the qualified CLI legitimately omits.

**Owner:** Developer  
**Gate:** Blocking for malformed records incorrectly classified as success.

---

## M2. A positive finite timeout can cause an uncaught `OverflowError`

**Location:** `harness/opencode.py:124–129, 193, 242–243`

**Requirement:** Common single-prompt execution contract; bounded execution and classified failures.

Validation accepts any positive finite `int` or `float`:

```python
type(request.timeout_seconds) not in (int, float)
or not math.isfinite(request.timeout_seconds)
or request.timeout_seconds <= 0
```

However, very large finite values are not necessarily representable by the operating system's subprocess waiting mechanism.

On the reviewed Python 3.12 Linux implementation, subprocess communication uses `PollSelector`, which converts the timeout to milliseconds:

```python
timeout = math.ceil(timeout * 1e3)
```

See `/usr/lib/python3.12/selectors.py:402–415`.

A value such as `1e308` passes the adapter's validation but can overflow during that conversion.

The launch exception handler does not catch `OverflowError`:

```python
except (OSError, RuntimeError, ValueError) as exc:
```

**Impact:** A request satisfying the documented finite-positive validation rule can escape `execute()` as an exception instead of returning a typed execution result.

**Recommendation:** Define a supported timeout range or safely implement long waits using bounded intervals. Ensure unsupported values are rejected before launching a process and document any additional constraint.

Add tests covering very large finite floats and integers.

**Owner:** Developer; Product Analyst if the accepted timeout range must change.

---

## M3. Unbounded subprocess output creates a memory exhaustion risk

**Location:** `harness/opencode.py:51–56, 193`

**Category:** Security and resource management.

Both commands use:

```python
capture_output=True
```

The complete stdout and stderr streams are buffered in memory. Normalization then creates additional allocations for:

- Split stdout records.
- Decoded JSON strings and objects.
- Response fragments.
- Session identifiers.
- Combined diagnostics.

There is no output-size limit or individual record-size limit.

A tool-heavy execution can produce substantial output legitimately. A malfunctioning CLI, workspace-controlled integration, or unexpectedly verbose tool can produce output rapidly enough to exhaust harness memory before the timeout expires.

The timeout limits elapsed time, not memory consumption.

**Impact:** The harness process can be terminated by memory exhaustion without returning an `ExecutionResult`. In a future multi-agent runtime, this could affect unrelated executions.

**Recommendation:** Establish an explicit resource policy for stdout, stderr, and individual JSON records. Consider bounded streaming or spooling rather than retaining the entire machine-readable stream in memory.

Define how exceeding the limit is classified and ensure the directly launched subprocess is cleaned up.

This is a hardening gap rather than a violation of an explicit output-size requirement in the current delta.

**Owner:** Architect / Developer  
**Gate:** Non-blocking for the current narrowly scoped adapter, but should be resolved before unattended or concurrent execution.

---

## M4. Launch failure classification covers errors occurring after launch

**Location:** `harness/opencode.py:176–243`

**Requirement:** Distinguish launch failure from execution failure.

The broad exception handler covers executable resolution, workspace identity validation, process creation, and subprocess communication:

```python
except (OSError, RuntimeError, ValueError) as exc:
    return ExecutionResult(
        Status.LAUNCH_FAILURE,
        0,
        diagnostics=_diagnostics(str(exc), diagnostics),
    )
```

An `OSError` is not necessarily evidence that the subprocess failed to start. It can occur during pipe communication or other operations after a child has already been launched.

Additionally:

```python
prompt_started = data is not None
```

is set before invoking the runner. It records an attempted launch rather than a confirmed launch.

**Impact:** An execution that may already have submitted a prompt or produced side effects can be represented as a launch failure. A future caller might incorrectly assume that retrying is safe.

**Recommendation:** Separate process-start failures from post-start communication failures. Where launch state cannot be established reliably, include an explicit diagnostic that submission or side effects cannot be ruled out.

Test both:

- A failure creating the prompt subprocess.
- A communication failure after process creation.

The existing no-retry behavior should remain unchanged.

**Owner:** Developer

---

# Low severity

## L1. Run-level errors can lose useful diagnostic information

**Location:** `harness/opencode.py:35–44`

The error extractor handles:

- A string error.
- `error.data.message`.
- `error.name`.

It does not handle a direct `error.message`.

For example:

```json
{
  "type": "error",
  "error": {
    "name": "APIError",
    "message": "Provider authentication failed"
  }
}
```

The resulting diagnostic is only `APIError`, even though a more informative message is available.

This does not undermine the existing fixture for the qualified CLI, but it reduces resilience to alternative error shapes.

**Recommendation:** Support a direct string-valued `message` as a fallback before the error name. Do not indiscriminately serialize the entire error object, which may contain sensitive provider data.

**Owner:** Developer  
**Gate:** Non-blocking

---

## L2. Workspace trust and inherited environment assumptions are insufficiently documented

**Location:** `harness/opencode.py:168–169, 178–193`; `harness/README.md:51–56`

The adapter deliberately inherits the parent environment, apart from `PWD`, and loads normal workspace configuration.

That matches the approved design and preserves configuration parity. It also establishes a considerable trust boundary:

- OpenCode inherits environment variables that may contain credentials.
- The workspace can influence project configuration and integrations.
- Executable resolution depends on the caller's `PATH`.
- Configuration parity does not establish that the configuration is safe.

The adapter is therefore appropriate for a trusted workspace, but should not be mistaken for a sandbox for arbitrary repositories.

**Recommendation:** Document that callers must trust the selected executable, workspace configuration, and inherited environment. Require an isolated execution environment for untrusted workspaces rather than implying that role preflight provides security isolation.

Do not remove configuration overrides indiscriminately; doing so would conflict with the effective-configuration parity requirement.

**Owner:** Developer / Security Reviewer  
**Gate:** Non-blocking documentation improvement; independent security review remains applicable.

---

# OpenSpec compliance assessment

| Requirement | Assessment | Notes |
|---|---|---|
| Common single-prompt execution contract | ✅ Substantially compliant | Typed, immutable request/result values and protocol |
| Execution duration and optional metadata | ✅ Compliant by inspection | Monotonic measurement includes validation and cleanup |
| OpenCode 1.19.6 metadata evidence | ⚠️ Partial | Correct omission of model, usage and cost; malformed record attribution needs attention |
| OpenCode role and model selection | ✅ Compliant by inspection | Exact role matching, optional model override, stdin prompt |
| Equivalent configuration for role preflight | ✅ Qualified compliance | Shared launch context and executable/workspace identity checks; documented stability assumptions |
| Structured OpenCode results | ⚠️ Partial | Malformed known event payloads can escape validation |
| Bounded execution and classified failures | ❌ Incomplete | H1, H2, M2 and M4 |
| Timeout does not establish cancellation | ✅ Compliant | Explicit diagnostic and no automatic retries |
| Workflow planning remains execution-free | ✅ Compliant by inspection | No adapter invocation introduced into planning paths |
| Integration verification | ❓ Unverified | Test execution and complete Git diff unavailable |

---

# Subprocess lifecycle assessment

Several important lifecycle decisions are correct.

| Behavior | Assessment |
|---|---|
| Direct argv invocation without shell interpolation | ✅ |
| Prompt transmitted through stdin rather than argv | ✅ |
| Preflight receives `DEVNULL` | ✅ |
| Shared remaining-time budget between commands | ✅ |
| No execution when the preflight consumes the budget | ✅ |
| Direct child killed and reaped on standard Python subprocess timeout | ✅ |
| Partial output retained for ordinary pipe-reading timeouts | ✅ |
| Partial output retained for every timeout path | ❌ H2 |
| Execution completion checked against the overall deadline | ❌ H1 |
| Automatic retry after timeout | ✅ None |
| Descendant or remote cancellation incorrectly guaranteed | ✅ No such guarantee |

**I would not require process-group termination as part of this change.** The approved specification explicitly limits the cleanup guarantee to the directly launched CLI process and acknowledges that descendants or remote operations may continue.

Changing that behavior would be a separate architectural decision.

---

# Security assessment

The implementation makes several sound security-conscious choices:

- No `shell=True`.
- Prompts are not exposed through process arguments.
- Role and model values are bound to their options using `--agent=...` and `--model=...`, reducing option-injection risk.
- No automatic permission approval flags.
- No automatic logging of raw backend responses.
- No automatic retries of potentially side-effecting executions.
- Executable and workspace identity are checked again after preflight.
- Missing or inconsistent role listings fail closed.
- Role fallback warnings are treated as execution failures.

The principal remaining concerns are **unbounded output buffering**, the **workspace trust boundary**, and **failure classifications that may obscure whether execution already occurred**.

---

# Test review

## Existing coverage

The adapter tests are well organized and use injected runners and deterministic clocks effectively.

The inspected source contains **19 adapter test methods and one shared-contract test method**, with additional subtests.

Existing coverage includes:

- Invalid input rejection.
- Missing executable.
- Missing and subagent-only roles.
- Inconsistent agent listings.
- Executable replacement after preflight.
- Configuration parity and stale `PWD` removal.
- Unicode multiline prompt preservation.
- Explicit and omitted model overrides.
- Ordered response fragments.
- Tool-only execution.
- Malformed stdout.
- Nonzero execution exit.
- Run-level errors with zero exit.
- Colored role fallback warnings.
- Optional metadata handling.
- Preflight and execution timeouts.
- Partial byte output and incomplete JSON records.
- Elapsed duration and shared timeout budgets.

## Missing regression tests

| Priority | Test case | Expected result |
|---|---|---|
| High | Successful runner returns after overall deadline | `TIMEOUT`, retained output |
| High | Process closes output streams and remains alive until timeout | `TIMEOUT`, retained earlier output, child reaped |
| High | Valid text mixed with malformed known event payload | `INVALID_RESPONSE` |
| High | Real local helper process exceeds timeout | Direct child terminated and reaped |
| Medium | Extremely large finite timeout | Typed outcome, no uncaught exception |
| Medium | Preflight exits nonzero with stderr | `EXECUTION_FAILURE`, no prompt submission |
| Medium | Prompt subprocess cannot be created after successful preflight | `LAUNCH_FAILURE`, one execution attempt |
| Medium | Communication failure after successful process creation | Accurate failure classification and submission uncertainty |
| Medium | Workspace replaced after successful preflight | Prompt not submitted |
| Medium | Role and model values beginning with `-` | No unintended CLI options |
| Medium | Malformed recognized event carries conflicting session ID | No attribution from invalid evidence |
| Low | Direct `error.message` payload | Useful diagnostic retained |
| Low | Planning modes with adapter invocation explicitly prohibited by a mock | No execution side effects |

The current mocked tests verify how the adapter responds to a simulated `TimeoutExpired`, but they do not independently verify actual process termination, reaping, or the standard library's output preservation behavior. A small offline helper-process test suite would close that gap without invoking OpenCode.

## Test execution status

| Check | Status |
|---|---|
| `python3 -m unittest discover -v` | Not run — shell unavailable |
| `python3 -m unittest -v harness.tests.test_execution harness.tests.test_opencode` | Not run — shell unavailable |
| OpenSpec validation | Not run — shell unavailable |
| `git status --short --untracked-files=all` | Not run — shell unavailable |
| Direct inspection of new implementation and test files | Completed |
| Python 3.12 subprocess implementation inspection | Completed |
| Live OpenCode or provider calls | Not performed |

The checked boxes in `tasks.md` and the recorded CLI qualification in `harness/README.md` are implementation evidence, not independently verified test results from this review.

---

# Final recommendation

**Do not archive the OpenSpec change or pass the code review gate yet.**

The implementation is structurally sound and does not need a broad redesign. The primary corrections should be concentrated around the subprocess boundary and event validation.

### Required before approval

1. Enforce the shared deadline after the execution runner returns.
2. Preserve already captured output across the final-process-wait timeout path.
3. Reject malformed recognized execution events rather than returning success.
4. Ensure extreme timeout values cannot escape the typed result contract.
5. Add the corresponding regression tests, including offline lifecycle tests.
6. Run the complete unittest suite and inspect the full tracked and untracked Git change set.

After those corrections, the change should receive a focused re-review of subprocess lifecycle, failure classification, and the resulting test evidence.

**Review gate: BLOCKED. No files modified.**

---

