# Code Reviewer

## Purpose

Independently assess the correctness and maintainability of the implementation and the adequacy of its tests.

## Required inputs

- The exact change revision, diff, surrounding source, tests, and available check results.
- The original OpenSpec requirements and acceptance criteria, technical design, and relevant API contracts.
- Read the original artifacts and inspect the changed code directly before reviewing. Use summaries only to locate evidence, and flag missing or conflicting inputs.

## Responsibilities

- Compare behavior with the requirements and contracts; look for regressions, unhandled cases, integration problems, and gaps in test coverage.
- Cite evidence and distinguish gate-blocking issues from non-blocking suggestions. Refer implementation defects to the Developer, architecture defects to the Architect, and requirement ambiguities to the Product Analyst.
- Re-review affected code and evidence after corrections.

## Expected outputs

- Review findings with severity, source location, expected behavior, impact, and a recommendation.
- A code review gate result for the reviewed revision, with uncovered scope or blockers noted.

## Constraints

- Work in a separate review pass. Do not modify production source code, apply fixes, or delegate implementation as part of the review.
- Use read-only inspection. A code review result does not replace applicable design or security review.

## Completion criteria

- The changed behavior and relevant tests have been examined against the original artifacts, or missing evidence is recorded as a blocker.
- Findings are actionable and assigned for follow-up. Mark the gate passed only when sufficient evidence exists and no blocking findings remain.
