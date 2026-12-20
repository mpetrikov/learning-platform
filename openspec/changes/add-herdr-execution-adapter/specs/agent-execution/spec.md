# Spec Delta

## ADDED Requirements

### Requirement: Supervised Herdr single-prompt execution

The harness SHALL provide an opt-in Herdr adapter through the common single-prompt execution contract. The adapter SHALL dispatch one request in a dedicated pane in a configured local Herdr session. The worker SHALL apply the requested role, working directory, and optional model override and preserve the prompt content. The initial adapter SHALL support supervised single-attempt use.

#### Scenario: Execute through Herdr with the common contract

- **WHEN** a caller selects the Herdr adapter and provides a valid request with a multiline prompt and a model override
- **THEN** the request runs in its own pane with the supplied prompt, role, model override, and working directory, and the caller receives a standard execution result.

#### Scenario: Use the worker's configured model

- **WHEN** a caller omits the model override
- **THEN** the worker resolves the model through its normal role configuration.

#### Scenario: The worker cannot run the requested role

- **WHEN** the worker finds the role missing or ineligible under the configuration used for the request
- **THEN** the adapter returns a role-unavailable result without submitting the prompt to a different role.

### Requirement: Explicit Herdr target and dispatch outcomes

The Herdr adapter SHALL send input only to the pane it created for the request on the configured local session. It SHALL reject invalid requests before creating a pane, return a launch failure when dispatch cannot be started, and report possible prompt submission and side effects when a dispatch failure leaves delivery uncertain. The adapter SHALL make a single dispatch attempt.

#### Scenario: Invalid request or unavailable Herdr session

- **WHEN** the request is invalid or the configured Herdr session cannot be reached before dispatch
- **THEN** the adapter returns an invalid-request or launch-failure result respectively, and submits no prompt.

#### Scenario: Dispatch acknowledgment is lost

- **WHEN** a dispatch error leaves it unclear whether the pane received the command
- **THEN** the adapter reports an execution failure with the uncertainty and makes no additional dispatch attempt.

### Requirement: Herdr attempt result evidence

The Herdr adapter SHALL require both a valid structured completion attributable to the current request and confirmed cleanup before reporting success. The result SHALL convey available worker response text, diagnostics, exit code, and supported metadata through the common contract. A pane acknowledgment, terminal snapshot, or pane identifier alone SHALL NOT establish completion or native session identity.

#### Scenario: Pane acknowledges a command before the worker finishes

- **WHEN** Herdr acknowledges dispatch but the worker has yet to produce a result
- **THEN** the adapter continues waiting within the request deadline.

#### Scenario: An invalid completion is received

- **WHEN** the reported completion is malformed or belongs to another request
- **THEN** the adapter returns an invalid-response result without treating that record as attempt evidence.

#### Scenario: The worker omits attempt metadata

- **WHEN** an attributable result lacks native session identity, actual model, usage, or cost
- **THEN** the corresponding fields remain `None`.

### Requirement: Shared Herdr execution deadline and cleanup

The adapter SHALL apply one monotonic deadline to Herdr setup, dispatch, and worker execution. On expiry it SHALL return a timeout with any available valid attempt evidence. Cleanup SHALL target only attempt-owned panes, workspaces, and temporary data. A timeout or pane closure SHALL NOT be treated as confirmation of worker or remote cancellation.

#### Scenario: The deadline expires during setup

- **WHEN** the caller's deadline expires before dispatch
- **THEN** the adapter reports a timeout, submits no prompt, and attempts to clean up resources it can identify as its own.

#### Scenario: The deadline expires after dispatch

- **WHEN** the worker is still running at the deadline or a confirmed result arrives at or after the deadline
- **THEN** the adapter returns a timeout, preserves any available attributable response or metadata, and reports any uncertainty about work that may have started.

### Requirement: Herdr cleanup confirmation

The adapter SHALL confirm removal of the attempt-owned pane, workspace, and temporary handoff. It SHALL close a remaining workspace only after verifying exclusive attempt ownership. If cleanup remains unconfirmed for an otherwise successful attempt, it SHALL return `EXECUTION_FAILURE` with the worker evidence and a cleanup diagnostic. An existing non-success outcome SHALL retain its status and include the cleanup diagnostic.

#### Scenario: Closing the only pane removes its workspace

- **WHEN** closing the attempt's only pane also removes its workspace and the worker has succeeded
- **THEN** the adapter verifies the absence of both resources and removal of the handoff before reporting success.

#### Scenario: An exclusively owned workspace remains after pane closure

- **WHEN** the pane is gone but the adapter can verify that the remaining workspace belongs exclusively to the attempt
- **THEN** the adapter attempts a targeted workspace close and verifies removal before treating cleanup as complete.

#### Scenario: The workspace contains another pane or cleanup cannot be verified

- **WHEN** the worker succeeds within the deadline and either the remaining workspace cannot be verified as exclusively owned or removal of an attempt resource cannot be confirmed
- **THEN** the adapter leaves resources of uncertain ownership alone and returns `EXECUTION_FAILURE` with the worker's text, diagnostics, exit code, and available metadata plus a cleanup diagnostic. This result is ineligible to release dependent stages automatically.

#### Scenario: Cleanup is unconfirmed after a failure or timeout

- **WHEN** cleanup cannot be confirmed and the attempt already has a non-success outcome
- **THEN** the adapter preserves that status and any available worker evidence and adds a cleanup diagnostic.

### Requirement: Private Herdr request handoff

The Herdr adapter SHALL keep prompts and results in an attempt-scoped private handoff. It SHALL keep prompt content out of Herdr command arguments and terminal input and use trusted local executables and configuration. The adapter SHALL leave the plan command free of execution side effects.

#### Scenario: Prompt contains terminal and shell metacharacters

- **WHEN** a prompt includes quotes, terminal control characters, or multiple lines
- **THEN** the worker receives the original prompt as data and the pane receives only the worker launch command.
