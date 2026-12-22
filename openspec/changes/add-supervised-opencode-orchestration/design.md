# Design

## Context

`build_plan` orders stages and filters them by scope. The SDLC definition lists dependencies, artifact names, and stage types. It does not resolve artifact names to project files or run checks. `ExecutionAdapter` accepts one role, prompt, working directory, timeout, and optional model. Its result does not certify that required artifacts exist.

## Goals

Run the saved plan in a trusted local project under direct operator control. Keep OpenCode-specific behavior in the existing adapter. The [proposal](proposal.md) defines the deferred work.

## Decisions

1. **Save and validate a fixed run.** Require an explicit project directory when creating or reopening a run. Resolve it to a canonical path. Save the applicable plan, dependencies, artifact mapping, and selected change references in one project-local SQLite database. Store stage outcomes, attempt IDs, artifact evidence, and approval decisions. Keep state private and outside version control. Set `PRAGMA user_version` to `1` in the same transaction that creates the schema. Initialize a new database only on explicit creation when no database exists. On reopen, check the version, SQLite integrity, and expected schema and run records before using stored state. Reopening a missing database, an unreadable or corrupt database, or an unsupported schema version blocks state changes and dispatch. Report the path and cause, including the expected and stored versions when available. Preserve the existing database and its sidecar files for operator recovery. Automatic migration, repair, and reset are outside this milestone.
2. **Share a lock across runs of the same project.** Derive one stable lock path from the canonical project root, regardless of the run ID or caller directory. Keep the lock file in the private project state directory. Hold an OS-level exclusive lock for mutating operations, including from the eligibility check through external work and the final outcome commit. Return a busy result if another process holds the lock. Release ownership when the process exits. Read-only inspection can read committed state without taking the execution lock. The lock does not block runs in other project roots.
3. **Separate the one-stage operation from the caller's policy.** The MVP entry point calls the one-stage operation once per explicit advance. The operation checks eligibility, runs at most one stage, and returns a structured outcome such as completed, waiting for approval, blocked, failed, or run complete. A future run-until-approval-or-failure policy can call the same operation again after a completed stage and stop on any other outcome. The MVP exposes only single-stage advance. The runner receives an `ExecutionAdapter`; the entry point selects OpenCode. Pass the saved project root as the working directory. Deterministic gates use trusted check handlers. A missing handler blocks the gate.
4. **Handle interruptions as uncertain outcomes.** Commit an in-progress record before calling the adapter or starting a check. Commit the outcome and output evidence afterward. A crash between these writes may leave unknown side effects. An unresolved interrupted attempt blocks dispatch in every run for that project even after the process lock is released. The operator must confirm prior work has stopped before clearing that block through verified completion or ending the interrupted run. Failed and timed-out attempts are never replayed in this milestone.
5. **Use a project-supplied artifact mapping.** Accept a declarative JSON mapping at run creation and save the validated mapping with the run. Keys are artifact IDs from the applicable workflow. A file entry uses `kind: files` with one or more project-relative paths. A revision entry uses `kind: revision` and takes the revision ID from recorded evidence. The same resolver serves every project. It does not infer paths from repository names or run commands from the mapping. Validate IDs, entry types, and path boundaries. Resolve paths inside the project root and reject symlink escapes. Output paths may be absent before their producer runs. Check required inputs before dispatch and outputs before completion. Record the producer and content digests for files, or the verified revision ID for revision evidence. Supply original paths and revision IDs to consumers. A successful agent result without valid outputs stays blocked.
6. **Record human decisions separately.** An applicable approval waits for an explicit approve or reject action tied to the run, gate, and reviewed evidence. Take the operator identity from the local operator context and record the time. Compare current evidence to the approved record before dispatch. If it changed, require a fresh approval based on valid evidence. Recording a decision never advances the run.

## Risks / Trade-offs

- A local lock controls harness calls. It cannot stop processes that survived an interruption. Operator checks are required before accepting recovered evidence.
- A project can change outside the harness. Recheck inputs, approvals, and revision evidence before dispatch. Keep the project under operator control during each step.
- Output and state may contain sensitive project details. Keep state private, store only required evidence and diagnostics, and rely on trusted workspace and adapter configuration.

## Migration Plan

Add the supervised operations as an opt-in entry point. Keep current planner and direct adapter usage available.
