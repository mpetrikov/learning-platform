## Context

The SDLC and role documents already define the handoffs. OpenCode points to the role files directly. The initial planner needs a local representation that works for either execution mode and can be validated using the Python standard library.

## Decisions

- Store the DAG in `harness/workflows/sdlc.json` and reference roles by their Markdown filename stems. Dependency conditions use the same scope as the producing stage. A required dependency must be active whenever its consumer is active.
- Declare original artifact inputs and producing stages explicitly. Validate every combination of the four scope flags. For UI work, the architect and frontend developer receive the original UI artifacts, and frontend implementation follows UX approval.
- Make the UI design flag activate frontend implementation and design review. Reserve requirements and architecture approval stages for every plan because the CLI has no significance input. Keep UX approval conditional on UI design and release approval after the verified candidate.
- Require the requirements decision as an input to UX/UI design and architecture. Planning consumes the architecture decision and the UX decision when UI design applies. Topological grouping puts each dependent stage in a later group than its approval. When architecture needs the original UI artifacts, it starts after UX/UI design and can run while those artifacts are being approved.
- Identify a common integrated revision after both applicable implementation stages. QA and reviews can then run independently. Use topological groups with at most one source modifier in Herdr and one stage per group in OpenCode. Break ties in definition order.

## Risks and Trade-offs

- The CLI displays planned handoffs and approvals. Evidence collection and the evaluation of gate results belong to a future runtime.
- A fixed DAG represents one pass. Corrections and revalidation described in the SDLC need a later execution workflow.
