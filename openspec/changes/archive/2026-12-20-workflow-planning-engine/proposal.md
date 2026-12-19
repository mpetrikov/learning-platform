## Why

The harness describes the SDLC in Markdown, so tools cannot derive a plan or check that it preserves the required artifact handoffs and approvals. A local planning command will make those decisions explicit before execution is introduced.

## What Changes

- Define the SDLC as a machine-readable workflow with stage applicability, artifact handoffs, and approval prerequisites for design, architecture, planning, and release.
- Add a Python 3.12 CLI for sequential OpenCode plans and parallel Herdr plans that serialize source modifications.
- Validate the workflow definition and cover planning behavior with unit tests.

## Capabilities

### New Capabilities

- `workflow-planning`: Validate the SDLC and compute a scope-aware execution plan.

### Modified Capabilities

None.

## Impact

The change adds a Python standard-library package under `harness` and documentation for its CLI. The CLI produces plans locally.
