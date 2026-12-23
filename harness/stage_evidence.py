"""Artifact evidence checks shared by stage execution and recovery."""

import json
from collections.abc import Mapping
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from .artifacts import (
    ArtifactBinding, ArtifactError, ArtifactEvidence, GitRevisions, capture_files, require_distinct_files,
)
from .run_state import PlannedStage, RunSnapshot, StageStatus, _gate_pass
from .workflow import REVIEW_RESPONSE


REPORTS = frozenset({"test-results", "code-review-result", "design-review-result", "security-review-result"})


class CheckoutDriftError(ArtifactError):
    """The current checkout cannot represent the recorded revision."""


def artifact_binding(run: RunSnapshot, artifact: str) -> ArtifactBinding:
    return ArtifactBinding.parse(artifact, run.artifact_mapping.get(artifact))


def _producer(run: RunSnapshot, artifact: str) -> PlannedStage | None:
    return next((stage for stage in run.plan if artifact in stage.outputs), None)


def _input_evidence(run: RunSnapshot, artifact: str) -> dict | None:
    producer = _producer(run, artifact)
    if producer is not None:
        record = run.stages[producer.id]
        artifacts = record.evidence.get("artifacts")
        if record.status is StageStatus.SUCCEEDED and isinstance(artifacts, dict):
            item = artifacts.get(artifact)
            if isinstance(item, dict):
                if producer.kind == "agent":
                    verify_saved_production(run, producer)
                elif producer.kind == "deterministic_gate":
                    _gate_pass(record.evidence["gate_pass"], producer, record.attempt_id)
                return item
        raise ArtifactError(f"Artifact {artifact!r} lacks output evidence from stage {producer.id!r}")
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


def resolve_inputs(
    run: RunSnapshot, stage: PlannedStage, git: GitRevisions, *, check_checkout: bool = True,
) -> dict[str, ArtifactEvidence]:
    if REPORTS.intersection(stage.required_artifacts):
        verify_report_bindings(run)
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
    if check_checkout:
        verify_input_checkout(run, inputs, git)
    integrated = inputs.get("integrated-revision")
    for name in sorted(REPORTS.intersection(inputs)):
        saved_report_passed(run, name, inputs[name], integrated.revision if integrated else None)
    return inputs


def verify_input_checkout(run: RunSnapshot, inputs: Mapping[str, ArtifactEvidence], git: GitRevisions) -> None:
    for name, item in inputs.items():
        if item.revision is not None and _producer(run, name) is not None:
            verify_checkout(git, name, item.revision)


def verify_checkout(git: GitRevisions, name: str, revision: str, *, clean: bool = True) -> None:
    try:
        head = git.head(clean=clean)
    except ArtifactError as exc:
        raise CheckoutDriftError(str(exc)) from exc
    if head != revision:
        raise CheckoutDriftError(f"Artifact {name!r} does not match the checked-out revision")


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


def verify_report_bindings(run: RunSnapshot) -> None:
    paths = {}
    for artifact in sorted(REPORTS):
        if _producer(run, artifact) is None or artifact not in run.artifact_mapping:
            continue
        binding = artifact_binding(run, artifact)
        if binding.kind != "files" or len(binding.paths) != 1 or binding.reuse_original:
            raise ArtifactError(f"Bind report {artifact!r} to one generated JSON file")
        paths[artifact] = binding.resolve(run.project_root, artifact)
    require_distinct_files(paths)


def report_template(artifact: str, stage_id: str, attempt_id: str, revision: str) -> dict[str, str | bool]:
    return {
        "artifact_id": artifact,
        "stage_id": stage_id,
        "attempt_id": attempt_id,
        "revision": revision,
        "passed": False,
    }


def verify_report(
    run: RunSnapshot, artifact: str, files: Mapping[str, str] | None, stage_id: str,
    attempt_id: str | None, revision: str | None,
) -> bool:
    if not files or len(files) != 1 or not attempt_id or not revision:
        raise ArtifactError(f"Report {artifact!r} requires file, attempt and integrated revision evidence")
    [(path, digest)] = files.items()
    try:
        content = (run.project_root / path).read_bytes()
        report = json.loads(content)
    except (OSError, ValueError, RecursionError) as exc:
        raise ArtifactError(f"Cannot read report {artifact!r}: {exc}") from exc
    if sha256(content).hexdigest() != digest:
        raise ArtifactError(f"Report {artifact!r} differs from its saved evidence")
    expected = report_template(artifact, stage_id, attempt_id, revision)
    if not isinstance(report, dict) or any(
        report.get(key) != value for key, value in expected.items() if key != "passed"
    ):
        raise ArtifactError(f"Report {artifact!r} has a mismatched artifact, producer, attempt or revision")
    if type(report.get("passed")) is not bool:
        raise ArtifactError(f"Report {artifact!r} requires a boolean passed result")
    return report["passed"]


def saved_report_passed(run: RunSnapshot, artifact: str, evidence: ArtifactEvidence, revision: str | None) -> bool:
    producer = _producer(run, artifact)
    if producer is None:
        raise ArtifactError(f"Report {artifact!r} has no producer in the saved plan")
    record = run.stages[producer.id]
    produced_revision = record.evidence["inputs"].get("integrated-revision", {}).get("revision")
    if revision is not None and produced_revision != revision:
        raise ArtifactError(f"Report {artifact!r} was not produced against the integrated revision")
    return verify_report(run, artifact, evidence.files, producer.id, record.attempt_id, produced_revision)


def prepare_outputs(
    run: RunSnapshot, stage: PlannedStage, inputs: Mapping[str, ArtifactEvidence],
) -> tuple[dict[str, tuple[Path, ...]], dict[str, dict[str, str | None]]]:
    if REPORTS.intersection(stage.outputs):
        verify_report_bindings(run)
        integrated = inputs.get("integrated-revision")
        if integrated is None or not integrated.revision:
            raise ArtifactError(f"Reports for {stage.id!r} require the integrated revision")
    paths, starting = {}, {}
    if stage.output_contract == REVIEW_RESPONSE:
        from .reviewer import review_destinations

        paths = review_destinations(run, stage, fresh=True)
        return paths, {
            name: {path.relative_to(run.project_root).as_posix(): None for path in files}
            for name, files in paths.items()
        }
    for name in stage.outputs:
        binding = artifact_binding(run, name)
        if binding.kind == "revision" and stage.kind != "deterministic_gate":
            raise ArtifactError(f"Artifact {name!r} requires revision evidence from a trusted check")
        if binding.reuse_original and (stage.kind != "agent" or stage.modifies_source):
            raise ArtifactError(f"Artifact {name!r} cannot reuse an original for stage {stage.id!r}")
        paths[name] = binding.resolve(run.project_root, name)
        if binding.kind == "files":
            starting[name] = {}
            for path in paths[name]:
                relative = path.relative_to(run.project_root).as_posix()
                if binding.reuse_original or path.exists():
                    starting[name].update(capture_files(run.project_root, name, (path,)).files)
                else:
                    starting[name][relative] = None
    if stage.kind in ("deterministic_gate", "approval"):
        originals = tuple(run.project_root / path for item in inputs.values() for path in (item.files or {}))
        require_distinct_files(paths, protected=originals)
    return paths, starting


def completion_evidence(
    run: RunSnapshot, stage: PlannedStage, started_inputs: object, revisions: Mapping[str, str],
    *, check_checkout: bool = True,
) -> dict[str, dict]:
    git = GitRevisions(run.project_root)
    current_inputs = {
        name: asdict(item) for name, item in resolve_inputs(run, stage, git, check_checkout=check_checkout).items()
    }
    if current_inputs != started_inputs:
        raise ArtifactError(f"Inputs for {stage.id!r} changed after the attempt started")
    outputs = capture_outputs(run, stage, revisions, git)
    if check_checkout and "integrated-revision" in revisions:
        verify_checkout(git, "integrated-revision", revisions["integrated-revision"])
    return outputs


def _verify_output_history(
    run: RunSnapshot, stage: PlannedStage, started: Mapping[str, object], outputs: Mapping[str, dict],
) -> None:
    starting = started.get("starting_outputs")
    if not isinstance(starting, dict):
        raise ArtifactError("Attempt has no recorded starting output evidence")
    file_outputs = {name for name, output in outputs.items() if output["kind"] == "files"}
    if starting.keys() != file_outputs:
        raise ArtifactError("Starting output evidence must match the declared file outputs")
    for name, output in outputs.items():
        binding = artifact_binding(run, name)
        if output["kind"] != binding.kind or (stage.kind == "agent" and binding.kind != "files"):
            raise ArtifactError(f"Artifact {name!r} has incompatible output evidence")
        files = output["files"]
        if files is None:
            continue
        before = starting[name]
        paths = {path.relative_to(run.project_root).as_posix() for path in binding.resolve(run.project_root, name)}
        if files.keys() != before.keys() or files.keys() != paths:
            raise ArtifactError(f"Artifact {name!r} output paths changed after the attempt started")
        if binding.reuse_original:
            if stage.kind != "agent" or stage.modifies_source or name in REPORTS:
                raise ArtifactError(f"Artifact {name!r} cannot reuse an original for stage {stage.id!r}")
            if files != before:
                raise ArtifactError(f"Original artifact {name!r} changed after the attempt started")
        elif any(digest == before[path] for path, digest in files.items()):
            raise ArtifactError(f"Artifact {name!r} was not produced by this attempt")


def verify_saved_production(run: RunSnapshot, stage: PlannedStage) -> None:
    if stage.outputs:
        saved = run.stages[stage.id].evidence
        _verify_output_history(run, stage, saved, saved["artifacts"])
        if stage.output_contract == REVIEW_RESPONSE:
            from .reviewer import review_destinations

            for name, files in review_destinations(run, stage, fresh=False).items():
                current = asdict(capture_files(run.project_root, name, files))
                if current != saved["artifacts"][name]:
                    raise ArtifactError(f"Review output {name!r} differs from its saved evidence")


def verify_production(
    run: RunSnapshot, stage: PlannedStage, attempt_id: str, started: Mapping[str, object],
    outputs: Mapping[str, dict],
) -> None:
    _verify_output_history(run, stage, started, outputs)
    reports = REPORTS.intersection(outputs)
    if reports:
        verify_report_bindings(run)
        revision = started["inputs"].get("integrated-revision", {}).get("revision")
        for name in sorted(reports):
            verify_report(run, name, outputs[name]["files"], stage.id, attempt_id, revision)
