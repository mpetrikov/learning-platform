## 1. Workflow definition and validation

- [x] 1.1 Encode the SDLC stages, approval gates, and original artifact handoffs in JSON. Verify them with the definition tests.
- [x] 1.2 Validate the schema, dependencies, role references, cycles, and applicable artifact handoffs. Add tests for invalid definitions.

## 2. Planning and CLI

- [x] 2.1 Implement sequential and parallel grouping, with tests for dependency order, source writer serialization, and integrated review inputs.
- [x] 2.2 Add and document the CLI, including scope flags and skipped-stage reasons. Exercise the CLI in both modes and test invalid mode handling.

## 3. Approval dependencies

- [x] 3.1 Require requirements approval before UX/UI design and architecture. Preserve applicable UI artifact dependencies and verify the updated order in both CLI modes.
- [x] 3.2 Add regression tests for requirements, UX/UI and architecture approvals, and conditional design and architecture concurrency in both modes. Run the full suite.
