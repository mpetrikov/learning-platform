# Tasks

Apply this plan after the maintainer approves the design. Use the two delta specifications as acceptance criteria. Finish and verify each stage before advancing.

## 1. Reviewer permissions (H1)

- [ ] 1.1 Define the supervised reviewer response contract and selection for the updated workflow. Supply exactly the stage's findings and result IDs and the report template for the current attempt. Preserve QA behavior and document saved-run compatibility.
- [ ] 1.2 Implement stage-scoped validation and publication using existing artifact handling. Keep reviewer edit, bash, and task denials. Verify report identity, destination ownership, evidence freshness, and integrated revision before accepting completion.
- [ ] 1.3 Test all three reviewers offline with the effective OpenCode permission rules and fixture adapter responses. Cover fresh authorized outputs, denied direct tool writes, QA compatibility, invalid or foreign artifacts, protected or aliased paths, false results, partial publication, and recovery without replay. Include a version-gated OpenCode 1.19.6 configuration check that submits no prompt.

## 2. Original artifact handoffs (M1 and M2)

- [ ] 2.1 Extend the built-in integration check and new workflow mapping with one deterministic baseline-to-candidate diff file. Preserve revision-only integration for saved plans with that contract. Pass the diff and verified revision to code review.
- [ ] 2.2 Add regression coverage for a multi-commit diff with a deletion, identical trees, and a stale diff or checkout. Verify a modified diff cannot authorize dependent work.
- [ ] 2.3 Pass the original design system to the planner when UX/UI design applies. Test that UI planning requires the binding and other scopes do not.

## 3. Documentation and lifecycle contracts (M3, L1, L2)

- [ ] 3.1 Update shared, planner, developer, and operator instructions to freeze the mapped implementation plan and reconcile the editable task list against verified outcomes after the run closes. Document mapping, ownership, evidence boundaries, and saved-run handling. Check the documented example against a representative offline run.
- [ ] 3.2 Add reproducible environment setup, version checks, non-interactive CLI discovery, safe authentication, and a complete description of the current role-based model and variant policy. Explain the standalone model override and current supervised complexity routing limits.
- [ ] 3.3 Run the full offline suite, workflow scope matrix, qualified effective configuration checks, strict OpenSpec validation, and Git diff checks. Confirm only in-scope changes and preserve existing CRLF differences.
