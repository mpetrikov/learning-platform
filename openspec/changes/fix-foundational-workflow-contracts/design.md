# Design

## Context

The current checkout is at `ab3bfe0`. The existing changes to four tracked files disappear when Git ignores carriage returns at line endings. The [original report](review-astra-foundation.md) is preserved separately from this plan.

| Finding | Current evidence | Disposition |
| --- | --- | --- |
| H1 | `opencode.jsonc:51`, `:63`, and `:75` deny edit, bash, and task for the three reviewers. `harness/workflows/sdlc.json:147`, `:160`, and `:170` still require two outputs each. The agent prompt requires file writes in `harness/orchestration.py:242–256`. | Confirmed blocker for all plans. Stage 1. |
| M1 | `harness/roles/code-reviewer.md:9` requires the diff. `harness/workflows/sdlc.json:146` passes the candidate revision without the baseline or diff. Ordinary shell inspection is denied. | Confirmed code review handoff gap. Stage 2. |
| M2 | `harness/roles/planner.md:10` requires the applicable design system. The UI dependency in `harness/workflows/sdlc.json:69` omits it. | Confirmed UI handoff gap. Stage 2. |
| M3 | `AGENTS.md:9` requires task synchronization. `harness/workflows/sdlc.json:76`, `:86`, `:103`, `:118`, and `:131` produce and consume the task plan as evidence. The README does not resolve the conflict when the mapping points to the same OpenSpec task file. | Confirmed conditional lifecycle gap. Stage 3. |
| L1 | `harness/README.md:3`, `:25`, `:104`, and `:166` document parts of the environment. The baseline non-interactive WSL shell still required explicit discovery of the nvm CLI directory. | Confirmed bootstrap documentation gap. Stage 3. |
| L2 | `harness/ROADMAP.md:60` calls for role and complexity routing. `opencode.jsonc:3–92` provides fixed role models and variants. The standalone request accepts a model override in `harness/README.md:113–119`. | Confirmed policy documentation gap. Stage 3. |
| L3 | `harness/ROADMAP.md:11` marks the milestone complete. The Herdr change design records observations at lines 7–9, and task 1.1 tracks later adapter qualification. The original smoke procedure is missing. | Confirmed reproducibility gap. Tracked in the Herdr change. |

## Goals / Non-Goals

Enable independent reviews in supported supervised OpenCode runs, preserve original evidence, and make setup and lifecycle instructions reproducible. Keep one attempt per explicit advance, the approval lifecycle, checkout verification, and provider-neutral execution types. Leave deferred execution modes and hardening outside this change.

## Decisions

### Stage 1. Publish reports through Harness

OpenCode 1.19.6 listed wildcard edit, bash, and task denials for all reviewers. An offline `agent list` probe with `OPENCODE_PERMISSION` loaded a fixed file rule globally, ahead of the reviewer denials. A separate probe with `OPENCODE_CONFIG_CONTENT` showed a fixed edit rule under only the selected reviewer, with its wildcard edit denial and bash and task denials still present. These probes inspected rules only. They exercised neither writes nor glob, alias, symlink, or tool semantics. Checked-in static patterns cannot derive exact paths from each run's artifact mapping. A per-run permission overlay would also couple path authorization to OpenCode's configuration and tool behavior.

Keep the reviewer tool denials. Use the existing backend-neutral response text to carry a single JSON object for these three supervised stages. Its keys must be exactly the two expected artifact IDs. The findings value is nonempty Markdown text. The result value follows the current report schema. The prompt supplies artifact IDs and the expected report identity. The response contains no destination paths. QA keeps the existing file output contract.

After a successful adapter result, validate the whole response before publication. Reject duplicate keys, missing or extra artifacts, malformed values, and an incorrect stage, attempt, revision, or artifact ID. Validate distinct project-relative destinations against the current stage mapping and existing protected input, path safety, and overwrite rules. Allow publication only to the stage's authorized generated outputs. Reject aliases, reused originals, and destinations that already exist for a reviewer publication. Do not create a passing stage if publication is partial. Use the existing evidence and safe file publication mechanisms. Revalidate evidence and the integrated checkout before trusting completion. A valid `passed: false` report records the review result and cannot pass the quality gate.

Keep the publication logic at the supervised stage boundary. Do not place it in the OpenCode adapter. Keep existing recovery semantics. For a partial publication, the run remains failed or unresolved under the existing rules. Recovery must still verify all original outputs and may not replay the reviewer. Existing runs keep their saved stage contracts and evidence. Document how to start a fresh run for the updated workflow. The implementation must make that distinction explicit and avoid silently reinterpreting existing attempts.

The boundary assumes a trusted local OpenCode installation and workspace configuration. The mechanism restricts publication; it does not create an OS sandbox for plugins or processes. Offline tests must check effective reviewer permissions and the actual supervised prompt-to-publication contract for all three roles, including rejection paths and file ownership boundaries.

### Stage 2. Carry original change evidence

Extend the existing integration check with one file output, `code-review-diff`, for new workflow plans. It contains full baseline and candidate commit IDs and the deterministic difference between those two trees. Use fixed Git options and direct argument passing. Disable external diff, text conversion, and rename heuristics. Preserve file additions, edits, deletions, and binary changes. Rename pairs can appear as an addition and a deletion. Compare the verified baseline and candidate trees, including all surviving changes across multiple commits. Allow a labeled empty diff when the committed trees match. Do not use working-tree contents or a diff against only the candidate's parent.

Publish the immutable evidence only after the existing integration checks pass. Bind it to a new project-owned ignored file and record it with the integrated revision under the existing evidence rules. Code review depends on both, and a changed checkout or diff prevents use of stale evidence. The integration handler must preserve the existing revision-only contract for saved plans declaring that contract. Keep approval and trusted gate rules. Satisfy the reviewer role's diff requirement through this artifact without opening shell access.

Add `design-system` to the planner's conditional inputs when UX/UI design applies. Reuse the same original external binding used by UX/UI design, frontend implementation, and design review.

### Stage 3. Document operator contracts

Use a planner-produced run-specific snapshot for `implementation-tasks`. The planner owns publication and the operator owns the mapping. Freeze its paths and bytes once the run records it. The editable OpenSpec task list and the immutable snapshot use distinct paths and cannot alias protected inputs or outputs. Track actual completion during execution in run state and applicable verification reports. The operator reconciles the editable OpenSpec task list against verified outcomes after the run closes, before any archive action. If an editable OpenSpec file is independently bound as evidence, apply the same freeze. Requirements or plan changes during the run follow existing invalidation and approval rules, with a fresh run when required.

Document the verified WSL2 and POSIX local filesystem setup, Python 3.12, Git, Node 24.24.0, OpenSpec 2.4.1, and OpenCode 1.19.6. Include non-interactive PATH discovery and offline checks. Explain local OpenCode authentication for both providers without capturing credential values in files, prompts, or logs. Describe the current fixed role models and variants, provider defaults, the standalone override, and the lack of complexity-based selection in the supervised CLI. No dynamic routing change is proposed.

Track the original Herdr smoke procedure separately in the active adapter change. Keep adapter qualification and implementation outside this chain.

### Stage 4. Enforce the SDLC plan contract at run creation

The [follow-up review](review-astra-foundation-followup.md) confirmed M4 at revision `412c5b6`. A newly created plan could retain the SDLC Code Reviewer while omitting either side of the diff handoff.

Stage 4 used the canonical `code-review` stage and `code-reviewer` role together to identify the SDLC review contract. Stage 5 replaces this classification rule. At the common run creation boundary, require a deterministic `integration` dependency that uniquely produces `code-review-diff` and `integrated-revision`. Require the review stage to consume both. Validate the effective inputs after resolving active conditional dependencies. Generic plans outside this stage contract retain their existing behavior.

Apply the check before persisting a new run. Keep the saved-plan reader and SQLite schema unchanged so historical revision-only runs retain their original contracts and evidence rules.

### Stage 5. Fail-closed workflow classification

The [Stage 4 review](review-astra-stage4.md) reproduced two cases where an inconsistent stage ID or agent role disabled the new-run check.

Declare the SDLC contract in the workflow definition and carry it into plans. At run creation, classify plans before validating their effective handoff. Either reviewer identifier, the reserved code review report artifacts, or SDLC quality or release gate identifiers independently identify SDLC intent. Check active and skipped stages. An unknown or conflicting declaration fails. A generic declaration cannot override reserved SDLC identifiers. Display names do not affect classification.

A supervised SDLC plan requires an active `code-review` agent with role `code-reviewer`. Reject any inconsistent use of either reviewer identifier, including in a skipped stage. Then enforce Stage 4's Integration handoff on the resolved plan. Standalone Integration and other plans without SDLC declarations or reserved markers can still use the generic API. A plan stripped of every SDLC declaration and reserved marker is indistinguishable from a generic plan.

This check applies to creation only. The saved-plan format and schema stay the same.

## Risks / Trade-offs

Reviewer responses can be malformed or incomplete. Fail the stage clearly without inventing a passing report. The strict output contract must be tested with fixtures without a model. Review artifacts and diff files must stay out of the integrated checkout's tracked contents. The E2E operator must provide evidence for visual and interaction states when a design review needs it. Offline validation cannot establish provider entitlement or model behavior. A live supervised run remains a later step.
