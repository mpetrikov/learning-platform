"""Advance one saved SDLC stage under the project execution lock."""

import json
import math
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path

from .approval_evidence import ApprovalReview
from .artifacts import ArtifactError, ArtifactEvidence
from .execution import AdapterTimeoutValidation, ExecutionAdapter, ExecutionRequest, ExecutionStatus, execution_evidence
from .reviewer import publish_review_response, response_template
from .run_state import (
    InterruptedAttemptError,
    PlannedStage,
    ProjectBusyError,
    RunExecution,
    RunSnapshot,
    RunStateError,
    RunStore,
    StageStatus,
    operator_identity,
    review_approval,
)
from .stage_evidence import REPORTS, artifact_binding, report_template
from .workflow import REVIEW_RESPONSE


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
        if stage is None:
            try:
                execution.verify_gates(None)
            except ArtifactError as exc:
                return AdvanceResult(AdvanceStatus.BLOCKED, diagnostics=str(exc))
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

        if stage.kind == "agent" and isinstance(self.adapter, AdapterTimeoutValidation):
            try:
                self.adapter.validate_timeout(timeout)
            except ValueError as exc:
                return AdvanceResult(AdvanceStatus.BLOCKED, stage.id, diagnostics=str(exc))

        try:
            if stage.kind == "approval":
                return AdvanceResult(
                    AdvanceStatus.WAITING_APPROVAL, stage.id, diagnostics="Human approval is required",
                    approval=execution.review_approval(stage),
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
                if (
                    not isinstance(result, CheckResult) or type(result.passed) is not bool
                    or not isinstance(result.diagnostics, str)
                    or not isinstance(result.revisions, Mapping) or not isinstance(result.published, Mapping)
                    or (result.passed is False and (result.revisions or result.published))
                ):
                    raise ArtifactError("Invalid deterministic check result")
                status = AdvanceStatus.COMPLETED if result.passed is True else AdvanceStatus.FAILED
                diagnostics = result.diagnostics
                revisions = result.revisions
                published = result.published
            else:
                assert stage.role is not None
                request = ExecutionRequest(
                    stage.role, _prompt(run, stage, attempt_id, inputs, paths), run.project_root, timeout,
                )
                result = self.adapter.execute(request)
                evidence["execution"] = execution_evidence(result)
                diagnostics = result.diagnostics
                if result.status is ExecutionStatus.SUCCESS:
                    if stage.output_contract == REVIEW_RESPONSE:
                        execution.verify_gates(stage)
                        published = publish_review_response(run, stage, attempt_id, result.text, inputs, paths)
                        execution._record_review_publication(published)
                    status = AdvanceStatus.COMPLETED
                elif result.status is ExecutionStatus.TIMEOUT:
                    status = AdvanceStatus.TIMED_OUT
                else:
                    status = AdvanceStatus.FAILED
                    diagnostics = diagnostics or result.status.value
        except ArtifactError as exc:
            status = AdvanceStatus.FAILED
            if "execution" in evidence:
                evidence["completion_error"] = str(exc)
                diagnostics = "\n".join(filter(None, (diagnostics, str(exc))))
            else:
                diagnostics = str(exc)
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
                if "execution" in evidence:
                    evidence["completion_error"] = str(exc)
                execution.finish(StageStatus.FAILED, evidence)
        except RunStateError as exc:
            return AdvanceResult(
                AdvanceStatus.INTERRUPTED, stage.id, attempt_id, f"Cannot confirm the saved attempt outcome: {exc}"
            )
        return AdvanceResult(status, stage.id, attempt_id, diagnostics)


def inspect_approval(store: RunStore, run_id: str, stage_id: str) -> ApprovalReview:
    run = store.inspect(run_id)
    for stage in run.plan:
        status = run.stages[stage.id].status
        if stage.id == stage_id and stage.kind == "approval" and status in (StageStatus.PENDING, StageStatus.SUCCEEDED):
            return review_approval(run, stage)
        if status is not StageStatus.SUCCEEDED:
            break
    raise RunStateError(f"Approval {stage_id!r} is not ready for review")


def decide_approval(
    store: RunStore, run_id: str, stage_id: str, *, approved: bool, review_id: str,
) -> dict[str, str]:
    with store.execution(run_id) as execution:
        return execution.record_approval(
            stage_id, approved=approved, operator=operator_identity(), review_id=review_id,
        )


def _prompt(
    run: RunSnapshot, stage: PlannedStage, attempt_id: str, inputs: Mapping[str, ArtifactEvidence],
    paths: Mapping[str, tuple[Path, ...]],
) -> str:
    data = {
        "stage": stage.id,
        "change_references": run.change_refs,
        "original_inputs": {name: item.reference() for name, item in inputs.items()},
    }
    if stage.output_contract == REVIEW_RESPONSE:
        revision = inputs["integrated-revision"].revision
        assert revision is not None
        data["review_response"] = response_template(stage.id, attempt_id, revision)
        return (
            "Perform only the named SDLC review. Read the original inputs and use the recorded revision. "
            "Use read-only inspection. Return exactly one JSON object as your entire response, using the "
            "two artifact IDs in review_response as its keys. Replace the findings value with nonempty "
            "Markdown, including any blockers or limits. Preserve the result identity fields and set passed "
            "to the JSON boolean true only if the review passed. Harness publishes both files. "
            "Do not write files, include destination paths, approve gates, or start a later stage.\n\n"
            + json.dumps(data, ensure_ascii=False, indent=2)
        )
    generated, originals = {}, {}
    for name, files in paths.items():
        outputs = originals if artifact_binding(run, name).reuse_original else generated
        outputs[name] = [path.relative_to(run.project_root).as_posix() for path in files]
    data["expected_file_outputs"] = generated
    if originals:
        data["reused_original_outputs"] = originals
    report_instructions = ""
    if report_names := REPORTS.intersection(generated):
        revision = inputs["integrated-revision"].revision
        assert revision is not None
        data["json_reports"] = [
            {"path": generated[name][0], "template": report_template(name, stage.id, attempt_id, revision)}
            for name in sorted(report_names)
        ]
        report_instructions = (
            "For each entry in json_reports, write its template as a JSON object at the given path. "
            "Keep the identity fields exactly as supplied. Set passed to the JSON boolean true "
            "if the check passed or false if it failed. "
        )
    return (
        "Perform only the named SDLC stage in this project. Read the original inputs at the listed "
        "project-relative paths and use any recorded Git revisions. Write the expected file outputs. "
        "Preserve any reused originals exactly as provided. "
        + report_instructions
        + "Report blockers to the operator. Do not approve gates or start a later stage.\n\n"
        + json.dumps(data, ensure_ascii=False, indent=2)
    )
