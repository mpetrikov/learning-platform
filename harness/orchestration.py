"""Advance one saved SDLC stage under the project execution lock."""

import json
import math
import os
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from hashlib import sha256
from pathlib import Path

from .artifacts import ArtifactError, ArtifactEvidence, GitRevisions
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
from .stage_evidence import artifact_binding, capture_outputs, resolve_inputs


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
    approval: "ApprovalReview | None" = None


@dataclass(frozen=True)
class ApprovalReview:
    run_id: str
    stage_id: str
    review_id: str
    inputs: dict[str, ArtifactEvidence]


@dataclass(frozen=True)
class CheckContext:
    run: RunSnapshot
    attempt_id: str
    inputs: Mapping[str, ArtifactEvidence]
    output_paths: Mapping[str, tuple[Path, ...]]

    @property
    def project_root(self) -> Path:
        return self.run.project_root


@dataclass(frozen=True)
class CheckResult:
    passed: bool
    diagnostics: str = ""
    revisions: Mapping[str, str] = field(default_factory=dict)
    published: Mapping[str, ArtifactEvidence] = field(default_factory=dict)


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
        stage = run.next_stage()
        git = GitRevisions(run.project_root)
        try:
            if stage is None or stage.kind == "approval":
                execution.verify_gates(stage)
            _verify_approvals(run, stage, git)
        except ArtifactError as exc:
            return AdvanceResult(AdvanceStatus.BLOCKED, stage.id if stage else None, diagnostics=str(exc))
        if stage is None:
            return AdvanceResult(AdvanceStatus.RUN_COMPLETE)
        record = run.stages[stage.id]
        if record.status is StageStatus.REJECTED:
            return AdvanceResult(AdvanceStatus.BLOCKED, stage.id, diagnostics="Human approval was rejected")
        if record.status is not StageStatus.PENDING:
            reason = record.evidence.get("diagnostics", "")
            return AdvanceResult(AdvanceStatus.BLOCKED, stage.id, record.attempt_id,
                                 f"Previous attempt is {record.status}. {reason}".rstrip())
        handler = self.checks.get(stage.id) if stage.kind == "deterministic_gate" else None
        if stage.kind == "deterministic_gate" and handler is None:
            return AdvanceResult(AdvanceStatus.BLOCKED, stage.id, diagnostics="No trusted check handler configured")

        try:
            if stage.kind == "approval":
                return AdvanceResult(
                    AdvanceStatus.WAITING_APPROVAL, stage.id, diagnostics="Human approval is required",
                    approval=_review(run, stage, git),
                )
            attempt_id = execution.start(stage.id)
        except ArtifactError as exc:
            return AdvanceResult(AdvanceStatus.BLOCKED, stage.id, diagnostics=str(exc))

        inputs = execution.inputs
        paths = execution.output_paths
        evidence: dict[str, object] = {}
        revisions: Mapping[str, str] = {}
        published: Mapping[str, ArtifactEvidence] = {}
        try:
            if handler is not None:
                result = handler(CheckContext(run, attempt_id, inputs, paths))
                status = AdvanceStatus.COMPLETED if result.passed else AdvanceStatus.FAILED
                diagnostics = result.diagnostics
                revisions = result.revisions
                published = result.published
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

        evidence["diagnostics"] = diagnostics
        persisted = {
            AdvanceStatus.COMPLETED: StageStatus.SUCCEEDED,
            AdvanceStatus.TIMED_OUT: StageStatus.TIMED_OUT,
        }.get(status, StageStatus.FAILED)
        try:
            try:
                if status is AdvanceStatus.COMPLETED and handler is not None:
                    execution._record_gate_pass(revisions, published)
                execution.finish(persisted, evidence)
            except ArtifactError as exc:
                status = AdvanceStatus.BLOCKED
                diagnostics = "\n".join(filter(None, (diagnostics, str(exc))))
                evidence["diagnostics"] = diagnostics
                execution.finish(StageStatus.FAILED, evidence)
        except RunStateError as exc:
            return AdvanceResult(
                AdvanceStatus.INTERRUPTED, stage.id, attempt_id, f"Cannot confirm the saved attempt outcome: {exc}"
            )
        return AdvanceResult(status, stage.id, attempt_id, diagnostics)


def inspect_approval(store: RunStore, run_id: str, stage_id: str) -> ApprovalReview:
    run = store.inspect(run_id)
    stage, git = _reviewable_gate(run, stage_id)
    return _review(run, stage, git)


def decide_approval(
    store: RunStore, run_id: str, stage_id: str, *, approved: bool, review_id: str,
) -> dict[str, str]:
    with store.execution(run_id) as execution:
        run = execution.snapshot
        stage, git = _reviewable_gate(run, stage_id)
        review = _review(run, stage, git)
        if review_id != review.review_id:
            raise RunStateError(f"Approval {stage_id!r} review has changed. Inspect and review it again")
        execution.require_approval(stage_id, approved=approved)

        # POSIX project locking already limits decisions to local POSIX users.
        from pwd import getpwuid

        uid = os.geteuid()
        try:
            operator = getpwuid(uid).pw_name
        except KeyError:
            operator = str(uid)

        inputs = {key: asdict(value) for key, value in review.inputs.items()}
        outputs = _publish_approval(run, stage, review, operator, git) if approved else {}
        return execution.record_approval(
            stage.id, approved=approved, operator=operator, review_id=review_id, inputs=inputs, artifacts=outputs,
        )


def _reviewable_gate(run: RunSnapshot, stage_id: str) -> tuple[PlannedStage, GitRevisions]:
    for stage in run.plan:
        status = run.stages[stage.id].status
        if stage.id == stage_id and stage.kind == "approval" and status in (StageStatus.PENDING, StageStatus.SUCCEEDED):
            git = GitRevisions(run.project_root)
            _verify_approvals(run, stage, git)
            return stage, git
        if status is not StageStatus.SUCCEEDED:
            break
    raise RunStateError(f"Approval {stage_id!r} is not ready for review")


def _review(run: RunSnapshot, stage: PlannedStage, git: GitRevisions) -> ApprovalReview:
    inputs = resolve_inputs(run, stage, git)
    content = {
        "run_id": run.id, "stage_id": stage.id, "inputs": {key: asdict(value) for key, value in inputs.items()},
    }
    review_id = sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
    return ApprovalReview(run.id, stage.id, review_id, inputs)


def _verify_approvals(run: RunSnapshot, stage: PlannedStage | None, git: GitRevisions) -> None:
    for gate in run.prerequisites(stage):
        if gate.kind != "approval" or run.stages[gate.id].status is not StageStatus.SUCCEEDED:
            continue
        saved = run.stages[gate.id].evidence
        try:
            review = _review(run, gate, git)
            if saved["approval"]["review_id"] != review.review_id or saved["inputs"] != {
                key: asdict(value) for key, value in review.inputs.items()
            }:
                raise ArtifactError("reviewed evidence has changed")
            if saved["artifacts"] != capture_outputs(run, gate, {}, git):
                raise ArtifactError("the decision artifact has changed")
        except ArtifactError as exc:
            raise ArtifactError(f"Approval {gate.id!r} is stale: {exc}") from exc


def _publish_approval(
    run: RunSnapshot, stage: PlannedStage, review: ApprovalReview, operator: str, git: GitRevisions,
) -> dict[str, dict]:
    # The database is authoritative. An identical receipt can be reused if a commit was interrupted.
    receipt = (json.dumps({**asdict(review), "decision": "approve", "operator": operator}, indent=2, sort_keys=True)
               + "\n").encode()
    paths = []
    for name in stage.outputs:
        binding = artifact_binding(run, name)
        if binding.kind != "files":
            raise ArtifactError(f"Approval output {name!r} requires a file binding")
        paths.extend(binding.resolve(run.project_root, name))
    for path in dict.fromkeys(paths):
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                with path.open("xb") as stream:
                    stream.write(receipt)
            except FileExistsError:
                if not path.is_file():
                    raise ArtifactError(f"Approval receipt {path} is not a regular file")
                with path.open("rb") as stream:
                    if stream.read(len(receipt) + 1) != receipt:
                        raise ArtifactError(f"Approval receipt {path} already contains different content")
        except OSError as exc:
            raise ArtifactError(f"Cannot write approval receipt {path}: {exc}") from exc
    return capture_outputs(run, stage, {}, git)


def _prompt(
    run: RunSnapshot, stage: PlannedStage, inputs: Mapping[str, ArtifactEvidence],
    paths: Mapping[str, tuple[Path, ...]],
) -> str:
    generated, originals = {}, {}
    for name, files in paths.items():
        outputs = originals if artifact_binding(run, name).reuse_original else generated
        outputs[name] = [path.relative_to(run.project_root).as_posix() for path in files]
    data = {
        "stage": stage.id,
        "change_references": run.change_refs,
        "original_inputs": {name: item.reference() for name, item in inputs.items()},
        "expected_file_outputs": generated,
    }
    if originals:
        data["reused_original_outputs"] = originals
    return (
        "Perform only the named SDLC stage in this project. Read the original inputs at the listed "
        "project-relative paths and use any recorded Git revisions. Write the expected file outputs. "
        "Preserve any reused originals exactly as provided. "
        "Report blockers to the operator. Do not approve gates or start a later stage.\n\n"
        + json.dumps(data, ensure_ascii=False, indent=2)
    )
