# Tasks

Apply this plan after the maintainer approves the design. Use the two delta specifications as acceptance criteria. Finish and verify each stage before advancing.

## 1. Reviewer permissions (H1)

- [x] 1.1 Define the supervised reviewer response contract and selection for the updated workflow. Supply exactly the stage's findings and result IDs and the report template for the current attempt. Preserve QA behavior and document saved-run compatibility.
- [x] 1.2 Implement stage-scoped validation and publication using existing artifact handling. Keep reviewer edit, bash, and task denials. Verify report identity, destination ownership, evidence freshness, and integrated revision before accepting completion.
- [x] 1.3 Test all three reviewers offline with the effective OpenCode permission rules and fixture adapter responses. Cover fresh authorized outputs, denied direct tool writes, QA compatibility, invalid or foreign artifacts, protected or aliased paths, false results, partial publication, and recovery without replay. Include a version-gated OpenCode 1.19.6 configuration check that submits no prompt.

## 2. Original artifact handoffs (M1 and M2)

- [x] 2.1 Extend the built-in integration check and new workflow mapping with one deterministic baseline-to-candidate diff file. Preserve revision-only integration for saved plans with that contract. Pass the diff and verified revision to code review.
- [x] 2.2 Add regression coverage for a multi-commit diff with a deletion, identical trees, and a stale diff or checkout. Verify a modified diff cannot authorize dependent work.
- [x] 2.3 Pass the original design system to the planner when UX/UI design applies. Test that UI planning requires the binding and other scopes do not.

## 3. Documentation and lifecycle contracts (M3, L1, L2)

- [x] 3.1 Update shared, planner, developer, and operator instructions to freeze the mapped implementation plan and reconcile the editable task list against verified outcomes after the run closes. Document mapping, ownership, evidence boundaries, and saved-run handling. Check the documented example against a representative offline run.
- [x] 3.2 Add reproducible environment setup, version checks, non-interactive CLI discovery, safe authentication, and a complete description of the current role-based model and variant policy. Explain the standalone model override and current supervised complexity routing limits.
- [x] 3.3 Run the full offline suite, workflow scope matrix, qualified effective configuration checks, strict OpenSpec validation, and Git diff checks. Confirm only in-scope changes and preserve existing CRLF differences.

## 4. SDLC plan contract enforcement (M4)

- [x] 4.1 Enforce both sides of the original diff handoff for new supervised SDLC runs at the shared creation boundary. Preserve historical reads and generic plans.
- [x] 4.2 Verify missing handoff variants, historical creation and loading, modern execution, generic plans, and the full scope and mode matrix.
- [x] 4.3 Run full offline tests, strict OpenSpec validation, and Git diff checks. Record results in the roadmap.

## 5. Fail-closed workflow classification (M4)

- [x] 5.1 Preserve the Stage 4 review and reproduce both identity bypasses. Define an explicit SDLC contract and classify plans separately from validating the effective handoff.
- [x] 5.2 Reject missing, inconsistent, skipped, and misclassified reviews before persistence. Cover the previous M4 cases, modern SDLC plans, generic plans, and historical execution.
- [x] 5.3 Run the complete offline suite, all 32 planning combinations, strict OpenSpec validation, and Git diff checks. Record the results in the roadmap.
