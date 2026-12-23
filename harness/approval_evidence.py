"""Review snapshots and receipt evidence for human decisions."""

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path

from .artifacts import ArtifactError, ArtifactEvidence, GitRevisions
from .run_state import PlannedStage, RunSnapshot
from .stage_evidence import prepare_outputs, resolve_inputs


@dataclass(frozen=True)
class ApprovalReview:
    run_id: str
    stage_id: str
    review_id: str
    inputs: dict[str, ArtifactEvidence]
    stale_reason: str | None = None
    pending_decision: dict[str, str] | None = None


def review_id(run_id: str, stage_id: str, inputs: Mapping[str, object]) -> str:
    content = {"run_id": run_id, "stage_id": stage_id, "inputs": inputs}
    return sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def build_review(run: RunSnapshot, stage: PlannedStage) -> ApprovalReview:
    if stage.id == "release-approval":
        required = {"verified-release-candidate", "release-notes", "integrated-revision", "quality-gate-evidence"}
        if not required.issubset(stage.required_artifacts):
            raise ArtifactError("Saved release approval lacks revision or quality evidence. Create a new run")
    inputs = resolve_inputs(run, stage, GitRevisions(run.project_root), check_checkout=False)
    if stage.id == "release-approval":
        quality = run.stages.get("quality-gate")
        if (
            quality is None or not any(item.id == "quality-gate" and item.kind == "deterministic_gate"
                                       for item in run.prerequisites(stage))
            or inputs["integrated-revision"].revision is None
            or quality.evidence.get("inputs", {}).get("integrated-revision") != asdict(inputs["integrated-revision"])
            or quality.evidence.get("artifacts", {}).get("quality-gate-evidence") != asdict(inputs["quality-gate-evidence"])
        ):
            raise ArtifactError("Release approval requires quality evidence for the integrated revision")
    identity = review_id(run.id, stage.id, {name: asdict(item) for name, item in inputs.items()})
    return ApprovalReview(run.id, stage.id, identity, inputs)


def receipt_content(
    run_id: str, stage_id: str, identity: str, inputs: Mapping[str, object], operator: str,
) -> str:
    return json.dumps({
        "run_id": run_id, "stage_id": stage_id, "review_id": identity, "inputs": inputs,
        "decision": "approve", "operator": operator,
    }, indent=2, sort_keys=True) + "\n"


def receipt_outputs(
    run: RunSnapshot, stage: PlannedStage, review: ApprovalReview, content: str,
) -> tuple[dict[str, tuple[Path, ...]], dict[str, dict]]:
    paths, _ = prepare_outputs(run, stage, review.inputs)
    digest = sha256(content.encode()).hexdigest()
    evidence = {
        name: asdict(ArtifactEvidence("files", files={path.relative_to(run.project_root).as_posix(): digest
                                                      for path in files}))
        for name, files in paths.items()
    }
    return paths, evidence
