"""Advance one saved SDLC stage under the project execution lock."""

import json
import math
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path

from .artifacts import ArtifactBinding, ArtifactError, ArtifactEvidence, GitRevisions, capture_files
from .execution import ExecutionAdapter, ExecutionRequest, ExecutionStatus
from .run_state import (
    InterruptedAttemptError,
    PlannedStage,
    ProjectBusyError,
    RunExecution,
    RunSnapshot,
    RunStateError,
    RunStore,
    StageStatus,
)


class AdvanceStatus(StrEnum):
    COMPLETED = "completed"
    RUN_COMPLETE = "run_complete"
    WAITING_APPROVAL = "waiting_approval"
    BLOCKED = "blocked"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    INTERRUPTED = "interrupted"
    BUSY = "busy"


@dataclass(frozen=True)
class AdvanceResult:
    status: AdvanceStatus
    stage_id: str | None = None
    attempt_id: str | None = None
    diagnostics: str = ""


@dataclass(frozen=True)
class CheckContext:
    project_root: Path
    inputs: Mapping[str, ArtifactEvidence]
    output_paths: Mapping[str, tuple[Path, ...]]


@dataclass(frozen=True)
class CheckResult:
    passed: bool
    diagnostics: str = ""
    revisions: Mapping[str, str] = field(default_factory=dict)


CheckHandler = Callable[[CheckContext], CheckResult]


class SequentialOrchestrator:
    def __init__(
        self,
        store: RunStore,
        adapter: ExecutionAdapter,
        *,
        checks: Mapping[str, CheckHandler] | None = None,
    ):
        self.store = store
        self.adapter = adapter
        self.checks = dict(checks or {})

    def advance(self, run_id: str, *, timeout_seconds: float = 60) -> AdvanceResult:
        try:
            valid_timeout = (
                type(timeout_seconds) in (int, float) and timeout_seconds > 0 and math.isfinite(timeout_seconds)
            )
        except OverflowError:
            valid_timeout = False
        if not valid_timeout:
            return AdvanceResult(AdvanceStatus.BLOCKED, diagnostics="Timeout must be positive and finite")
        try:
            with self.store.execution(run_id) as execution:
                return self._advance(execution, timeout_seconds)
        except ProjectBusyError as exc:
            return AdvanceResult(AdvanceStatus.BUSY, diagnostics=str(exc))
        except InterruptedAttemptError as exc:
            return AdvanceResult(AdvanceStatus.INTERRUPTED, diagnostics=str(exc))
        except RunStateError as exc:
            return AdvanceResult(AdvanceStatus.BLOCKED, diagnostics=str(exc))

    def _advance(self, execution: RunExecution, timeout: float) -> AdvanceResult:
        run = execution.snapshot
        stage = next((item for item in run.plan if run.stages[item.id].status is not StageStatus.SUCCEEDED), None)
        if stage is None:
            return AdvanceResult(AdvanceStatus.RUN_COMPLETE)
        record = run.stages[stage.id]
        if record.status is not StageStatus.PENDING:
            reason = record.evidence.get("diagnostics", "")
            return AdvanceResult(AdvanceStatus.BLOCKED, stage.id, record.attempt_id,
                                 f"Previous attempt is {record.status}. {reason}".rstrip())
        missing = [dep for dep in stage.dependencies if run.stages[dep].status is not StageStatus.SUCCEEDED]
        if missing:
            return AdvanceResult(
                AdvanceStatus.BLOCKED, stage.id, diagnostics=f"Unfinished dependencies: {', '.join(missing)}"
            )
        if stage.kind == "approval":
            return AdvanceResult(AdvanceStatus.WAITING_APPROVAL, stage.id, diagnostics="Human approval is required")
        handler = self.checks.get(stage.id) if stage.kind == "deterministic_gate" else None
        if stage.kind == "deterministic_gate" and handler is None:
            return AdvanceResult(AdvanceStatus.BLOCKED, stage.id, diagnostics="No trusted check handler configured")

        git = GitRevisions(run.project_root)
        try:
            inputs = _resolve_inputs(run, stage, git)
            paths = {}
            for name in stage.outputs:
                binding = _binding(run, name)
                if handler is None and binding.kind == "revision":
                    raise ArtifactError(f"Artifact {name!r} requires revision evidence from a trusted check")
                paths[name] = binding.resolve(run.project_root, name)
        except ArtifactError as exc:
            return AdvanceResult(AdvanceStatus.BLOCKED, stage.id, diagnostics=str(exc))

        attempt_id = execution.start(stage.id)
        evidence: dict[str, object] = {"inputs": {key: asdict(value) for key, value in inputs.items()}}
        revisions: Mapping[str, str] = {}
        try:
            if handler is not None:
                result = handler(CheckContext(run.project_root, inputs, paths))
                status = AdvanceStatus.COMPLETED if result.passed else AdvanceStatus.FAILED
                diagnostics = result.diagnostics
                revisions = result.revisions
            else:
                assert stage.role is not None
                request = ExecutionRequest(stage.role, _prompt(run, stage, inputs, paths), run.project_root, timeout)
                result = self.adapter.execute(request)
                evidence["execution"] = asdict(result)
                diagnostics = result.diagnostics
                if result.status is ExecutionStatus.SUCCESS:
                    status = AdvanceStatus.COMPLETED
                elif result.status is ExecutionStatus.TIMEOUT:
                    status = AdvanceStatus.TIMED_OUT
                else:
                    status = AdvanceStatus.FAILED
                    diagnostics = diagnostics or result.status.value
        except ArtifactError as exc:
            status, diagnostics = AdvanceStatus.FAILED, str(exc)
        except Exception as exc:
            # The state remains in progress because external side effects are unknown.
            return AdvanceResult(AdvanceStatus.INTERRUPTED, stage.id, attempt_id, f"Attempt outcome is unknown: {exc}")

        if status is AdvanceStatus.COMPLETED:
            try:
                _verify_review_revision(run, inputs, git)
                evidence["artifacts"] = _capture_outputs(run, stage, revisions, git)
            except ArtifactError as exc:
                status = AdvanceStatus.BLOCKED
                diagnostics = "\n".join(filter(None, (diagnostics, str(exc))))

        evidence["diagnostics"] = diagnostics
        persisted = {
            AdvanceStatus.COMPLETED: StageStatus.SUCCEEDED,
            AdvanceStatus.TIMED_OUT: StageStatus.TIMED_OUT,
        }.get(status, StageStatus.FAILED)
        try:
            execution.finish(persisted, evidence)
        except RunStateError as exc:
            return AdvanceResult(
                AdvanceStatus.INTERRUPTED, stage.id, attempt_id, f"Cannot confirm the saved attempt outcome: {exc}"
            )
        return AdvanceResult(status, stage.id, attempt_id, diagnostics)


def _binding(run: RunSnapshot, artifact: str) -> ArtifactBinding:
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
        record = run.stages[stage.id]
        inputs = record.evidence.get("inputs")
        if record.status is StageStatus.SUCCEEDED and isinstance(inputs, dict) and artifact in inputs:
            item = inputs[artifact]
            if not isinstance(item, dict):
                raise ArtifactError(f"Artifact {artifact!r} has invalid saved input evidence")
            return item
    return None


def _resolve_inputs(run: RunSnapshot, stage: PlannedStage, git: GitRevisions) -> dict[str, ArtifactEvidence]:
    inputs = {}
    for name in stage.required_artifacts:
        binding = _binding(run, name)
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


def _capture_outputs(
    run: RunSnapshot, stage: PlannedStage, revisions: Mapping[str, str], git: GitRevisions,
) -> dict[str, dict]:
    outputs = {}
    for name in stage.outputs:
        binding = _binding(run, name)
        if binding.kind == "files":
            item = capture_files(run.project_root, name, binding.resolve(run.project_root, name))
        else:
            revision = revisions.get(name)
            if not isinstance(revision, str):
                raise ArtifactError(f"Artifact {name!r} lacks revision evidence from a trusted check")
            item = ArtifactEvidence("revision", revision=git.verify(revision))
        outputs[name] = asdict(item)
    return outputs


def _prompt(
    run: RunSnapshot, stage: PlannedStage, inputs: Mapping[str, ArtifactEvidence],
    paths: Mapping[str, tuple[Path, ...]],
) -> str:
    data = {
        "stage": stage.id,
        "change_references": run.change_refs,
        "original_inputs": {name: item.reference() for name, item in inputs.items()},
        "expected_file_outputs": {
            name: [path.relative_to(run.project_root).as_posix() for path in files] for name, files in paths.items()
        },
    }
    return (
        "Perform only the named SDLC stage in this project. Read the original inputs at the listed "
        "project-relative paths and use any recorded Git revisions. Write the declared file outputs. "
        "Report blockers to the operator. Do not approve gates or start a later stage.\n\n"
        + json.dumps(data, ensure_ascii=False, indent=2)
    )
