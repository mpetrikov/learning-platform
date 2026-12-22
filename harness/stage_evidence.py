"""Artifact evidence checks shared by stage execution and recovery."""

from collections.abc import Mapping
from dataclasses import asdict

from .artifacts import ArtifactBinding, ArtifactError, ArtifactEvidence, GitRevisions, capture_files
from .run_state import PlannedStage, RunSnapshot, StageStatus


def artifact_binding(run: RunSnapshot, artifact: str) -> ArtifactBinding:
    return ArtifactBinding.parse(artifact, run.artifact_mapping.get(artifact))


def _producer(run: RunSnapshot, artifact: str) -> str | None:
    return next((stage.id for stage in run.plan if artifact in stage.outputs), None)


def _input_evidence(run: RunSnapshot, artifact: str) -> dict | None:
    producer = _producer(run, artifact)
    if producer is not None:
        record = run.stages[producer]
        artifacts = record.evidence.get("artifacts")
        if record.status is StageStatus.SUCCEEDED and isinstance(artifacts, dict):
            item = artifacts.get(artifact)
            if isinstance(item, dict):
                return item
        raise ArtifactError(f"Artifact {artifact!r} lacks output evidence from stage {producer!r}")
    for stage in run.plan:
        if stage.kind == "approval":
            continue
        record = run.stages[stage.id]
        inputs = record.evidence.get("inputs")
        if record.status is StageStatus.SUCCEEDED and isinstance(inputs, dict) and artifact in inputs:
            item = inputs[artifact]
            if not isinstance(item, dict):
                raise ArtifactError(f"Artifact {artifact!r} has invalid saved input evidence")
            return item
    return None


def resolve_inputs(run: RunSnapshot, stage: PlannedStage, git: GitRevisions) -> dict[str, ArtifactEvidence]:
    inputs = {}
    for name in stage.required_artifacts:
        binding = artifact_binding(run, name)
        saved = _input_evidence(run, name)
        if binding.kind == "files":
            current = capture_files(run.project_root, name, binding.resolve(run.project_root, name))
        else:
            revision = git.head() if saved is None else saved.get("revision")
            if not isinstance(revision, str):
                raise ArtifactError(f"Artifact {name!r} lacks a recorded Git commit ID")
            current = ArtifactEvidence("revision", revision=git.verify(revision))
        if saved is not None and saved != asdict(current):
            raise ArtifactError(f"Artifact {name!r} differs from its saved evidence")
        inputs[name] = current
    _verify_review_revision(run, inputs, git)
    return inputs


def _verify_review_revision(run: RunSnapshot, inputs: Mapping[str, ArtifactEvidence], git: GitRevisions) -> None:
    for name, item in inputs.items():
        if item.kind == "revision" and _producer(run, name) is not None and git.head(clean=True) != item.revision:
            raise ArtifactError(f"Artifact {name!r} does not match the checked-out revision")


def capture_outputs(
    run: RunSnapshot, stage: PlannedStage, revisions: Mapping[str, str], git: GitRevisions,
) -> dict[str, dict]:
    outputs = {}
    for name in stage.outputs:
        binding = artifact_binding(run, name)
        if binding.kind == "files":
            item = capture_files(run.project_root, name, binding.resolve(run.project_root, name))
        else:
            revision = revisions.get(name)
            if not isinstance(revision, str):
                raise ArtifactError(f"Artifact {name!r} lacks revision evidence from a trusted check")
            item = ArtifactEvidence("revision", revision=git.verify(revision))
        outputs[name] = asdict(item)
    return outputs


def completion_evidence(
    run: RunSnapshot, stage: PlannedStage, started_inputs: object, revisions: Mapping[str, str],
) -> dict[str, dict]:
    git = GitRevisions(run.project_root)
    current_inputs = {name: asdict(item) for name, item in resolve_inputs(run, stage, git).items()}
    if current_inputs != started_inputs:
        raise ArtifactError(f"Inputs for {stage.id!r} changed after the attempt started")
    outputs = capture_outputs(run, stage, revisions, git)
    if "integrated-revision" in revisions and git.head(clean=True) != revisions["integrated-revision"]:
        raise ArtifactError("The integrated revision does not match the checked-out revision")
    return outputs
