## ADDED Requirements

### Requirement: Scoped independent review report publication

The supervised workflow SHALL allow the code, design, and security reviewers to produce their own findings and result through a structured stage response. Harness SHALL publish only the current stage's declared generated review files at validated project-relative destinations. The OpenCode reviewer configuration SHALL deny edit, shell execution, and delegation. The response SHALL NOT grant access to another destination.

#### Scenario: Publish a current independent review

- **WHEN** a reviewer returns a successful response containing both expected artifacts and a valid result for the current stage, attempt, and integrated revision
- **THEN** Harness SHALL publish the findings and result at the two authorized paths and verify their evidence before completing the stage.

#### Scenario: Reject invalid reviewer output

- **WHEN** a reviewer returns malformed content, an artifact outside its stage, or an incorrect report identity
- **THEN** Harness SHALL publish neither report and SHALL NOT complete the stage.

#### Scenario: Reject a protected output destination

- **WHEN** a review output would overwrite an existing file, alias a protected artifact, or escape the project root
- **THEN** Harness SHALL block publication and SHALL NOT complete the stage.

#### Scenario: Report a failed review or interrupted publication

- **WHEN** the review result is valid but reports failure, or publication fails before both files are verified
- **THEN** the quality gate SHALL NOT pass on that evidence. An incomplete publication SHALL NOT establish stage completion or authorize replay.

### Requirement: Original baseline-to-candidate review evidence

For the updated workflow, the integration check SHALL publish a deterministic comparison of the recorded source baseline and the verified integrated candidate. The comparison SHALL identify both commits and cover added, edited, and deleted files across the full tree difference. Code review SHALL require the comparison and its matching integrated revision. Missing or changed evidence SHALL block dependent work under the existing validation rules.

#### Scenario: Review changes spanning several commits

- **WHEN** the integrated candidate contains multiple commits and a file was deleted before the final commit
- **THEN** the published comparison SHALL include that deletion and the other surviving changes between the baseline and candidate.

#### Scenario: Review a matching baseline and candidate tree

- **WHEN** the baseline and candidate trees match
- **THEN** the check SHALL publish valid evidence that identifies the two commits and records an empty difference.

#### Scenario: Inspect saved plans

- **WHEN** an older run is opened after the workflow is updated
- **THEN** its saved plan and evidence SHALL remain inspectable and SHALL NOT be silently converted to the updated review contract.

### Requirement: Immutable implementation task evidence

The supervised workflow SHALL preserve the planner's bound task evidence for dependent stages. The operator SHALL keep the editable task tracker separate from the bound plan when progress updates would otherwise change that evidence. Progress reconciliation SHALL use verified stage outcomes and SHALL preserve the bound plan.

#### Scenario: Reconcile task progress

- **WHEN** a run closes and the operator reconciles OpenSpec tasks
- **THEN** verified outcomes SHALL determine task completion and the original bound implementation plan SHALL remain unchanged.

### Requirement: Validate the SDLC review handoff at run creation

Every new supervised plan with the SDLC Code Reviewer stage (`code-review` with role `code-reviewer`) SHALL depend on the deterministic Integration stage for `code-review-diff` and `integrated-revision`. Integration SHALL be the sole producer of both artifacts and Code Reviewer SHALL require both as effective inputs. This requirement applies at the shared run creation boundary. Generic plans outside the SDLC review contract SHALL retain their existing behavior.

#### Scenario: Reject an incomplete new SDLC plan

- **WHEN** any caller creates a supervised SDLC run with a missing producer or consumer side of the handoff
- **THEN** run creation SHALL fail before persisting the plan, including when the plan was built from a historical definition.

#### Scenario: Load historical SDLC evidence

- **WHEN** an existing revision-only SDLC run is opened
- **THEN** Harness SHALL retain its persisted contract and apply its original evidence rules.
