# agent-execution Specification

## Purpose

Let the harness run one agent prompt and consume the outcome through the same contract regardless of the execution backend.

## Requirements

### Requirement: Common single-prompt execution contract

The harness SHALL expose a backend-neutral interface for a single prompt. A request SHALL specify an agent role, prompt, working directory, and positive finite timeout, and MAY include a model override. Backends MAY enforce a documented maximum timeout. The result SHALL expose a typed outcome, response text, and failure diagnostics without requiring callers to parse backend output. The harness SHALL leave workflow planning free of execution side effects.

#### Scenario: Consume a result without knowing the backend

- **WHEN** a caller runs a prompt via an implementation of the shared interface
- **THEN** it can read the execution outcome and response text without handling backend-specific events or inspecting a process exit code.

#### Scenario: Preview a workflow plan

- **WHEN** the caller previews an OpenCode or Herdr plan
- **THEN** no agent or model is invoked.

### Requirement: Execution duration and optional metadata

Every result SHALL include nonnegative elapsed duration in seconds, measured from adapter entry to result finalization using a monotonic clock. The shared result SHALL retain optional session ID, actual model, token usage, and cost fields for backend evidence attributable to that attempt. Unavailable metadata SHALL be `None` without changing the execution outcome; incomplete usage or cost SHALL NOT be reported as an attempt total.

#### Scenario: Report available metadata for this attempt

- **WHEN** the backend identifies the session, the model that actually ran, and complete attempt-level token counts and cost in a known currency
- **THEN** the result exposes those values independently of the model requested and preserves genuine zero values.

#### Scenario: Omit unsupported or incomplete metadata

- **WHEN** the backend reports a session ID but does not identify a single actual model or provide complete evidence for any token count or cost total
- **THEN** the result includes the session ID without substituting the requested or configured model, fabricating usage or cost, or using cumulative session totals.

#### Scenario: Measure time when execution is rejected before launch

- **WHEN** validation rejects a request without launching OpenCode
- **THEN** the result includes the elapsed adapter time and no backend execution metadata.

### Requirement: OpenCode 1.19.6 metadata evidence

For the OpenCode 1.19.6 JSON Lines stream, the adapter SHALL return the unambiguous session ID from valid recognized records when available, including on failure. It SHALL return `None` for actual model, token usage, and cost. Additional metadata sources are deferred to the observability milestone.

#### Scenario: Requested model and per-step counters do not establish attempt metadata

- **WHEN** a request specifies a model override and the OpenCode 1.19.6 stream includes a session ID and per-step token or cost fields, even if those values are zero
- **THEN** the result exposes the session ID and leaves actual model, token usage, and cost as `None` without changing the execution outcome or inferring those values from the request, per-step counters, or cumulative session totals.

#### Scenario: Missing or conflicting session evidence

- **WHEN** the verified execution records contain no session ID or identify conflicting session IDs
- **THEN** the result leaves the session ID as `None` without changing the execution outcome.

### Requirement: OpenCode role and model selection

The OpenCode adapter SHALL run the request non-interactively in the requested working directory using the named agent and the prompt as supplied. If a model override is given, the adapter SHALL select that `provider/model`; otherwise it SHALL let OpenCode resolve its configured defaults. The adapter SHALL NOT submit the prompt if the named agent is unavailable or cannot run as a primary agent.

#### Scenario: Select a configured agent and override its model

- **WHEN** a caller selects `architect` and provides a model override for a multiline prompt
- **THEN** the adapter submits the complete prompt to that agent with the explicit model, using the requested workspace and its project configuration.

#### Scenario: Use existing model configuration

- **WHEN** the request selects a role but omits the model override
- **THEN** OpenCode resolves the model from its normal configuration for the selected role.

#### Scenario: Unavailable role

- **WHEN** the requested role is missing from the workspace's OpenCode configuration or is only a subagent
- **THEN** the adapter returns a role-unavailable failure without submitting the prompt to a fallback agent.

### Requirement: Equivalent OpenCode configuration for role preflight

The adapter SHALL verify role eligibility under the same effective OpenCode configuration as prompt execution. It SHALL fail without submitting the prompt if it cannot establish that the preflight uses equivalent configuration. If OpenCode reports a role fallback after launch, the adapter SHALL report failure.

#### Scenario: Apply a project or environment override consistently

- **WHEN** a workspace or environment override changes the availability of the requested role
- **THEN** preflight checks the same role availability that execution would see under that override.

#### Scenario: Preflight uses a different configuration mode

- **WHEN** the available preflight would load different configuration from the execution command
- **THEN** the adapter returns a failure and sends no prompt.

#### Scenario: Detect a fallback after a configuration change

- **WHEN** configuration changes after preflight and OpenCode reports that it fell back from the requested role
- **THEN** the adapter returns an execution failure rather than success.

### Requirement: Structured OpenCode results

The adapter SHALL normalize OpenCode's machine-readable output into a shared result. It SHALL preserve response text in event order, keep diagnostics separate, and report a success only when the process succeeds and emits usable execution events without a run-level error.

#### Scenario: Normalize a completed run

- **WHEN** OpenCode exits successfully after emitting response text in multiple events interleaved with tool or lifecycle events
- **THEN** the adapter returns a success with the text fragments in their original order, excluding tool and lifecycle data.

#### Scenario: Tool-only execution

- **WHEN** OpenCode exits successfully with a completed step but emits no response text and no run-level error
- **THEN** the adapter returns a success with empty response text.

#### Scenario: Unusable output on zero exit

- **WHEN** OpenCode exits zero without a valid run-level error and emits a malformed event or no usable execution events
- **THEN** the adapter reports an invalid-response failure with a diagnostic, even when a malformed event accompanies valid response text.

### Requirement: OpenCode event validation

The adapter SHALL validate required payloads for `text`, `reasoning`, `step_start`, `step_finish`, `tool_use`, and `error` events using the OpenCode 1.19.6 format. It SHALL tolerate well-formed envelopes for unknown event types. Malformed records SHALL NOT supply session metadata. Error diagnostics SHALL use available string messages, including `error.message`, without serializing raw error objects.

#### Scenario: Mixed valid and malformed session evidence

- **WHEN** a malformed recognized event carries a different session ID than a valid response event
- **THEN** the malformed event does not contribute session metadata and the valid event's ID remains available.

#### Scenario: Direct string error message

- **WHEN** a valid error contains a string-valued `error.message` and additional provider details
- **THEN** the diagnostics include the message without serializing the provider details.

### Requirement: Bounded OpenCode execution

The OpenCode adapter SHALL accept timeouts greater than zero and at most 86,400 seconds. It SHALL apply one monotonic deadline to role verification and prompt execution, checking it immediately upon return from each command. On expiry it SHALL terminate and reap the directly launched CLI process if active and report a timeout with available diagnostics, response text, and supported metadata. It SHALL preserve capture when output streams close before the child exits.

#### Scenario: Reject invalid requests before launching OpenCode

- **WHEN** required role or prompt content is blank, the workspace is not a directory, the timeout is invalid, or the model override is not in `provider/model` form
- **THEN** the adapter returns an invalid-request result without starting OpenCode.

#### Scenario: Deadline expires after some output

- **WHEN** the deadline expires while OpenCode is responding
- **THEN** the adapter returns a timeout with elapsed duration, available partial response text and diagnostics, and any attributable metadata that satisfies the result contract, without reporting incomplete usage or cost as a total.

#### Scenario: Deadline expires during preflight

- **WHEN** role verification exhausts the timeout budget
- **THEN** the adapter returns a timeout without submitting the prompt.

#### Scenario: A completed result arrives after the deadline

- **WHEN** the execution runner returns a successful result at or after the shared deadline
- **THEN** the adapter reports a timeout and preserves the available response text, diagnostics, and session metadata.

#### Scenario: Child closes its output streams before the deadline

- **WHEN** the child emits stdout and stderr, closes both streams, and remains running past the deadline
- **THEN** the adapter terminates and reaps it and includes the captured response and diagnostics in the timeout result.

### Requirement: Classified OpenCode process failures

The adapter SHALL distinguish a failure to start the CLI from a failure after process creation. If prompt submission or side effects cannot be ruled out, it SHALL communicate that uncertainty in the diagnostics. It SHALL NOT retry a failed or timed-out execution.

#### Scenario: CLI cannot be started

- **WHEN** the executable is missing or cannot be launched
- **THEN** the adapter returns a launch failure with an actionable diagnostic.

#### Scenario: Local process communication fails after launch

- **WHEN** the adapter encounters an I/O failure after starting the prompt process
- **THEN** it reports an execution failure, indicates that prompt submission and side effects are uncertain, and makes no further attempt.

#### Scenario: CLI or provider reports failure

- **WHEN** OpenCode exits nonzero or emits a run-level error even with a zero exit code
- **THEN** the adapter returns an execution failure with the available diagnostic and, when present, the exit code.

### Requirement: Timeout does not establish cancellation

A timeout SHALL NOT be treated as confirmation that descendant processes or remote operations stopped, or that no side effects occurred. A timeout alone SHALL NOT trigger an automatic retry.

#### Scenario: Local CLI exits after being terminated on timeout

- **WHEN** the directly launched CLI process has been reaped but the state of its descendants or remote operations is unknown
- **THEN** the outcome remains a timeout, with no assurance of cancellation and no automatic retry.
