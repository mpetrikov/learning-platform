"""Project-local state for supervised runs."""

import json
import os
import re
import sqlite3
import stat
from collections.abc import Iterator, Mapping, Sequence
from contextlib import ExitStack, closing, contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from enum import StrEnum
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

from .artifacts import ArtifactError, ArtifactEvidence, GitRevisions, publish_file
from .execution import ExecutionStatus, validate_execution_evidence
from .planning import Plan
from .workflow import GENERIC_CONTRACT, REVIEW_RESPONSE, SDLC_CONTRACT, STAGE_TYPES, validate_output_contract

if TYPE_CHECKING:
    from .approval_evidence import ApprovalReview

if os.name == "posix":
    import fcntl


SCHEMA_VERSION = 2
_GATE_PASS_VERSION = 1
_APPROVAL_FIELDS = {"approval", "pending_approval", "approval_history", "approval_invalidation"}
_SCHEMA = {
    "project": """CREATE TABLE project (
        singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
        root TEXT NOT NULL
    ) STRICT""",
    "runs": """CREATE TABLE runs (
        id TEXT PRIMARY KEY NOT NULL,
        plan TEXT NOT NULL,
        artifact_mapping TEXT NOT NULL,
        change_refs TEXT NOT NULL,
        stopped INTEGER NOT NULL DEFAULT 0 CHECK (stopped IN (0, 1))
    ) STRICT""",
    "stages": """CREATE TABLE stages (
        run_id TEXT NOT NULL REFERENCES runs(id),
        stage_id TEXT NOT NULL,
        status TEXT NOT NULL,
        attempt_id TEXT UNIQUE,
        started_order INTEGER,
        evidence TEXT NOT NULL DEFAULT '{}',
        resolution TEXT,
        PRIMARY KEY (run_id, stage_id)
    ) STRICT""",
}


class RunStateError(RuntimeError):
    """The requested state operation cannot be performed safely."""


class ProjectBusyError(RunStateError):
    """Another process holds the project lock."""


class InterruptedAttemptError(RunStateError):
    """A project attempt has no confirmed outcome."""


class StageStatus(StrEnum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    STOPPED = "stopped"
    REJECTED = "rejected"


@dataclass(frozen=True)
class PlannedStage:
    id: str
    kind: str
    role: str | None
    dependencies: tuple[str, ...]
    required_artifacts: tuple[str, ...]
    outputs: tuple[str, ...]
    modifies_source: bool
    output_contract: str | None = None


@dataclass(frozen=True)
class StageRecord:
    status: StageStatus
    attempt_id: str | None
    evidence: dict[str, object]
    resolution: dict[str, object] | None = None
    started_order: int | None = None


@dataclass(frozen=True)
class RunSnapshot:
    id: str
    project_root: Path
    plan: tuple[PlannedStage, ...]
    skipped: tuple[str, ...]
    artifact_mapping: dict[str, object]
    change_refs: tuple[str, ...]
    stages: dict[str, StageRecord]
    stopped: bool

    def next_stage(self) -> PlannedStage | None:
        return next((stage for stage in self.plan if self.stages[stage.id].status is not StageStatus.SUCCEEDED), None)

    def require_next_stage(self, stage_id: str, status: StageStatus) -> PlannedStage:
        stage = self.next_stage()
        if stage is None or stage.id != stage_id or self.stages[stage_id].status is not status:
            raise RunStateError(f"Stage {stage_id!r} is not {status} and next in run {self.id}")
        return stage

    def prerequisites(self, stage: PlannedStage | None) -> tuple[PlannedStage, ...]:
        if stage is None:
            return self.plan
        required = set(stage.dependencies)
        prerequisites = []
        for item in reversed(self.plan):
            if item.id in required:
                prerequisites.append(item)
                required.update(item.dependencies)
        return tuple(reversed(prerequisites))


def _strings(value: object) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise ValueError("expected a list of nonblank strings")
    return tuple(value)


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object")
    return value


def _nonblank(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _dumps(value: object) -> str:
    return json.dumps(value, allow_nan=False)


def _loads(value: str) -> object:
    decoded = json.loads(value)
    _dumps(decoded)  # Reject nonfinite numbers accepted by the standard decoder.
    return decoded


def _validate_version(db: sqlite3.Connection) -> None:
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version != SCHEMA_VERSION:
        raise ValueError(f"unsupported schema version {version}; expected {SCHEMA_VERSION}")


def _valid_file_records(files: object, *, allow_missing: bool = False) -> bool:
    return isinstance(files, dict) and bool(files) and all(
        isinstance(path, str) and path and not Path(path).is_absolute() and ".." not in Path(path).parts
        and (allow_missing and digest is None or isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest))
        for path, digest in files.items()
    )


def _validate_artifact_records(value: object, names: tuple[str, ...]) -> dict[str, object]:
    records = _object(value)
    if records.keys() != set(names):
        raise ValueError("Artifact evidence must match the stage's declared artifacts")
    for name, raw in records.items():
        artifact = _object(raw)
        kind, files, revision = artifact.get("kind"), artifact.get("files"), artifact.get("revision")
        if set(artifact) == {"kind", "files", "revision"}:
            if kind == "revision" and files is None and isinstance(revision, str):
                if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", revision):
                    continue
            if kind == "files" and revision is None and _valid_file_records(files):
                continue
        raise ValueError(f"Invalid evidence for artifact {name!r}")
    return records


def _validate_approval_evidence(run_id: str, stage: PlannedStage, evidence: dict, decision: str) -> None:
    from .approval_evidence import receipt_content, review_id

    inputs = _validate_artifact_records(evidence["inputs"], stage.required_artifacts)
    approval = _object(evidence["approval"])
    if (
        approval.get("decision") != decision
        or not _nonblank(approval.get("operator"))
        or not isinstance(approval.get("recorded_at"), str)
        or datetime.fromisoformat(approval["recorded_at"]).tzinfo is None
        or approval.get("review_id") != review_id(run_id, stage.id, inputs)
    ):
        raise ValueError("invalid approval decision")
    artifacts = _validate_artifact_records(evidence["artifacts"], stage.outputs if decision == "approve" else ())
    if artifacts:
        content = receipt_content(run_id, stage.id, approval["review_id"], inputs, approval["operator"])
        digest = sha256(content.encode()).hexdigest()
        if any(artifact["kind"] != "files" or set(artifact["files"].values()) != {digest}
               for artifact in artifacts.values()):
            raise ValueError("approval receipt evidence differs from its decision")
    if "approval_invalidation" in evidence:
        invalidation = _object(evidence["approval_invalidation"])
        if (
            decision != "approve" or invalidation.get("review_id") != approval["review_id"]
            or not isinstance(invalidation.get("reason"), str) or not invalidation["reason"]
            or not _nonblank(invalidation.get("operator"))
            or not isinstance(invalidation.get("recorded_at"), str)
            or datetime.fromisoformat(invalidation["recorded_at"]).tzinfo is None
        ):
            raise ValueError("invalid approval invalidation")


def _validate_approval_record(run_id: str, stage: PlannedStage, record: StageRecord) -> None:
    from .approval_evidence import receipt_content

    saved = record.evidence
    if record.attempt_id is not None or record.resolution is not None:
        raise ValueError("approval stage has agent attempt data")
    if record.status is StageStatus.PENDING:
        if record.started_order is not None or saved.keys() - {"pending_approval"}:
            raise ValueError("pending approval has an effective decision")
    elif record.status in (StageStatus.SUCCEEDED, StageStatus.REJECTED):
        _validate_approval_evidence(run_id, stage, saved, "approve" if record.status is StageStatus.SUCCEEDED else "reject")
        history = saved.get("approval_history", [])
        if not isinstance(history, list):
            raise ValueError("invalid approval history")
        for prior in history:
            _validate_approval_evidence(run_id, stage, _object(prior), "approve")
    else:
        raise ValueError("invalid approval stage status")
    if "pending_approval" in saved:
        pending = _object(saved["pending_approval"])
        if record.status is StageStatus.REJECTED or set(pending) != {"approval", "inputs", "artifacts", "receipt"}:
            raise ValueError("invalid pending approval")
        _validate_approval_evidence(run_id, stage, pending, "approve")
        approval = pending["approval"]
        receipt = receipt_content(run_id, stage.id, approval["review_id"], pending["inputs"], approval["operator"])
        if pending["receipt"] != receipt:
            raise ValueError("pending approval receipt differs from its decision")


def _gate_pass(
    value: object, stage: PlannedStage, attempt_id: str | None, *, allow_legacy: bool = False,
) -> dict[str, object]:
    """Read a gate pass, accepting unversioned evidence only for inspection."""
    if value is None:
        raise ValueError("No trusted passing result was recorded for this attempt")
    result = _object(value)
    fields = {"attempt_id", "artifacts"}
    legacy = result.keys() == fields
    if not legacy and (
        result.keys() != fields | {"version"}
        or type(result["version"]) is not int
        or result["version"] != _GATE_PASS_VERSION
    ):
        raise ValueError("Unsupported gate pass evidence format")
    if not attempt_id or result["attempt_id"] != attempt_id:
        raise ValueError("Gate pass does not match the recorded attempt")
    artifacts = _validate_artifact_records(result["artifacts"], stage.outputs)
    if legacy and not allow_legacy:
        raise ArtifactError(f"Gate {stage.id!r} has an unverifiable legacy pass")
    return artifacts


def _validate_outcome(
    stage: PlannedStage, status: StageStatus, evidence: Mapping[str, object], *, writing: bool = False,
) -> None:
    if "diagnostics" in evidence and not isinstance(evidence["diagnostics"], str):
        raise ValueError("Attempt diagnostics must be text")
    if evidence.keys() & _APPROVAL_FIELDS:
        raise ValueError("An execution attempt cannot record approval evidence")
    if status is not StageStatus.SUCCEEDED and "artifacts" in evidence:
        raise ValueError("Only a successful attempt can record completed artifacts")
    has_execution = "execution" in evidence
    if stage.kind == "deterministic_gate" and (has_execution or status is StageStatus.TIMED_OUT):
        raise ValueError("A deterministic gate cannot record an adapter outcome")
    completion_error = evidence.get("completion_error")
    if "completion_error" in evidence and (
        not isinstance(completion_error, str) or not completion_error.strip()
        or not has_execution or status is not StageStatus.FAILED
    ):
        raise ValueError("Invalid completion failure evidence")
    if not has_execution:
        return
    execution_status = validate_execution_evidence(evidence["execution"])
    expected = {
        ExecutionStatus.SUCCESS: StageStatus.SUCCEEDED,
        ExecutionStatus.TIMEOUT: StageStatus.TIMED_OUT,
    }.get(execution_status, StageStatus.FAILED)
    # Older v2 saved the artifact failure in diagnostics alone.
    if execution_status is ExecutionStatus.SUCCESS and status is StageStatus.FAILED:
        diagnostics = evidence.get("diagnostics", "")
        adapter_diagnostics = evidence["execution"]["diagnostics"]
        if completion_error or (
            not writing and diagnostics and diagnostics != adapter_diagnostics
            and (not adapter_diagnostics or diagnostics.startswith(adapter_diagnostics + "\n"))
        ):
            return
    if status is not expected or completion_error is not None:
        raise ValueError("Stage status conflicts with the recorded execution outcome")


def _verify_completion(
    run: RunSnapshot, stage: PlannedStage, attempt_id: str, started: Mapping[str, object],
    revisions: Mapping[str, str], claimed: object = None, *, check_checkout: bool = True,
) -> dict[str, dict]:
    from .stage_evidence import completion_evidence, verify_production

    expected = _validate_artifact_records(claimed, stage.outputs) if claimed is not None else None
    if stage.output_contract == REVIEW_RESPONSE:
        from .reviewer import review_destinations

        publication = started.get("review_publication")
        if publication is None or (expected is not None and expected != publication):
            raise ArtifactError("Completion requires both outputs from the recorded Harness review publication")
        review_destinations(run, stage, fresh=False)
        expected = publication
    actual = completion_evidence(run, stage, started["inputs"], revisions, check_checkout=check_checkout)
    if expected is not None and actual != expected:
        raise ArtifactError("Output evidence differs from the declared files or revisions")
    verify_production(run, stage, attempt_id, started, actual)
    return actual


def _output_revisions(artifacts: Mapping[str, dict]) -> dict[str, str]:
    return {name: item["revision"] for name, item in artifacts.items() if item["kind"] == "revision"}


def _save_stage(db: sqlite3.Connection, run: RunSnapshot, stage_id: str, record: StageRecord) -> None:
    with db:
        db.execute(
            "UPDATE stages SET status = ?, started_order = ?, evidence = ? WHERE run_id = ? AND stage_id = ?",
            (record.status, record.started_order, _dumps(record.evidence), run.id, stage_id),
        )
    run.stages[stage_id] = record


def operator_identity() -> str:
    from pwd import getpwuid

    uid = os.geteuid()
    try:
        return getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def _invalidation(reason: str) -> dict[str, str]:
    return {"reason": reason, "recorded_at": datetime.now(timezone.utc).isoformat()}


def _approval_staleness(
    db: sqlite3.Connection | None, run: RunSnapshot, stage: PlannedStage,
    review: "ApprovalReview | None" = None, error: ArtifactError | None = None,
) -> str | None:
    from .stage_evidence import capture_outputs

    record = run.stages[stage.id]
    if record.status is not StageStatus.SUCCEEDED:
        return None
    saved = record.evidence
    if "approval_invalidation" in saved:
        return saved["approval_invalidation"]["reason"]
    try:
        if error is not None:
            raise error
        assert review is not None
        if saved["approval"]["review_id"] != review.review_id or saved["inputs"] != {
            name: asdict(item) for name, item in review.inputs.items()
        }:
            raise ArtifactError("reviewed evidence has changed")
        if saved["artifacts"] != capture_outputs(run, stage, {}, GitRevisions(run.project_root)):
            raise ArtifactError("the decision artifact has changed")
    except ArtifactError as exc:
        reason = str(exc)
        if db is not None:
            invalidation = {
                **_invalidation(reason), "review_id": saved["approval"]["review_id"], "operator": operator_identity(),
            }
            _save_stage(db, run, stage.id, replace(record, evidence={**saved, "approval_invalidation": invalidation}))
        return reason
    return None


def _verify_gates(db: sqlite3.Connection | None, run: RunSnapshot, stage: PlannedStage | None) -> None:
    from .approval_evidence import build_review
    from .stage_evidence import verify_checkout, verify_input_checkout, verify_saved_production

    git = GitRevisions(run.project_root)
    prerequisites = run.prerequisites(stage)
    # Another commit can change the working copies of tracked artifacts. Check
    # the commit before using those copies to decide whether to invalidate evidence.
    for gate in prerequisites:
        record = run.stages[gate.id]
        if gate.kind != "deterministic_gate" or record.status is not StageStatus.SUCCEEDED:
            continue
        artifacts = _gate_pass(record.evidence["gate_pass"], gate, record.attempt_id)
        if "gate_invalidation" in record.evidence:
            continue
        revision = _output_revisions(artifacts).get("integrated-revision")
        if revision is None:
            continue
        try:
            git.verify(revision)
        except ArtifactError:
            continue  # Durable verification below records the invalid revision.
        verify_checkout(git, "integrated-revision", revision, clean=False)
    failures: dict[str, ArtifactError] = {}
    revisions: set[str] = set()
    reviews = []
    prior = run.plan if stage is None else run.plan[:run.plan.index(stage)]
    for agent in prior:
        if agent.kind != "agent" or run.stages[agent.id].status is not StageStatus.SUCCEEDED:
            continue
        try:
            verify_saved_production(run, agent)
        except ArtifactError as exc:
            failures[agent.id] = ArtifactError(f"Agent stage {agent.id!r} lacks valid production evidence: {exc}")
    for gate in prerequisites:
        record = run.stages[gate.id]
        if record.status is not StageStatus.SUCCEEDED:
            continue
        saved = record.evidence
        if gate.kind == "approval":
            error = next((failures[item.id] for item in run.prerequisites(gate) if item.id in failures), None)
            review = None
            if error is None:
                try:
                    review = build_review(run, gate)
                except ArtifactError as exc:
                    error = exc
            reason = _approval_staleness(db, run, gate, review, error)
            if reason is not None:
                failures[gate.id] = ArtifactError(f"Approval {gate.id!r} is stale: {reason}")
            elif "pending_approval" in saved:
                failures[gate.id] = ArtifactError(f"Approval {gate.id!r} has a pending decision")
            elif review is not None:
                reviews.append(review)
            continue
        if gate.kind != "deterministic_gate":
            continue
        if "gate_invalidation" in saved:
            failures[gate.id] = ArtifactError(f"Gate {gate.id!r} is stale: {saved['gate_invalidation']['reason']}")
            continue
        try:
            assert record.attempt_id is not None
            outputs = _output_revisions(saved["artifacts"])
            _verify_completion(
                run, gate, record.attempt_id, saved, outputs, saved["artifacts"],
                check_checkout=False,
            )
            if "integrated-revision" in outputs:
                revisions.add(outputs["integrated-revision"])
        except ArtifactError as exc:
            if db is not None:
                invalidated = {**saved, "gate_invalidation": _invalidation(str(exc))}
                _save_stage(db, run, gate.id, replace(record, evidence=invalidated))
            failures[gate.id] = ArtifactError(f"Gate {gate.id!r} is stale: {exc}")
    if failures:
        raise next(iter(failures.values()))
    for revision in sorted(revisions):
        verify_checkout(git, "integrated-revision", revision)
    for review in reviews:
        verify_input_checkout(run, review.inputs, git)


def review_approval(
    run: RunSnapshot, stage: PlannedStage, db: sqlite3.Connection | None = None,
) -> "ApprovalReview":
    from .approval_evidence import build_review
    from .stage_evidence import CheckoutDriftError, verify_input_checkout

    try:
        _verify_gates(db, run, stage)
        review = build_review(run, stage)
    except CheckoutDriftError:
        raise
    except ArtifactError as exc:
        _approval_staleness(db, run, stage, error=exc)
        raise
    reason = _approval_staleness(db, run, stage, review)
    verify_input_checkout(run, review.inputs, GitRevisions(run.project_root))
    pending = run.stages[stage.id].evidence.get("pending_approval")
    return replace(review, stale_reason=reason, pending_decision=pending["approval"] if pending else None)


def _read_plan(value: str) -> tuple[tuple[PlannedStage, ...], tuple[str, ...]]:
    payload = _object(_loads(value))
    items = payload["stages"]
    if not isinstance(items, list):
        raise ValueError("expected a list of planned stages")
    stages = []
    seen = set()
    for item in items:
        raw = _object(item)
        stage_id, kind, role = raw["id"], raw["kind"], raw["role"]
        if not isinstance(stage_id, str) or not stage_id.strip() or stage_id in seen:
            raise ValueError("invalid or duplicate stage ID")
        if not isinstance(kind, str) or kind not in STAGE_TYPES:
            raise ValueError(f"invalid stage type for {stage_id}")
        if kind == "agent":
            if not isinstance(role, str) or not role.strip():
                raise ValueError(f"missing role for {stage_id}")
        elif role is not None:
            raise ValueError(f"unexpected role for {stage_id}")
        dependencies = _strings(raw["dependencies"])
        modifies_source = raw["modifies_source"]
        if not seen.issuperset(dependencies) or not isinstance(modifies_source, bool):
            raise ValueError(f"invalid dependencies or source access for {stage_id}")
        stage = PlannedStage(
            stage_id, kind, role, dependencies, _strings(raw["required_artifacts"]),
            _strings(raw["outputs"]), modifies_source, raw.get("output_contract"),
        )
        validate_output_contract(stage_id, kind, role, stage.outputs, modifies_source, stage.output_contract)
        stages.append(stage)
        seen.add(stage_id)
    skipped = _strings(payload["skipped"])
    if seen.intersection(skipped) or len(set(skipped)) != len(skipped):
        raise ValueError("invalid skipped stages")
    return tuple(stages), skipped


def _save_plan(plan: Plan) -> str:
    if any(len(group) != 1 for group in plan.groups):
        raise RunStateError("Run state requires a sequential plan")
    ordered = tuple(stage for group in plan.groups for stage in group)
    active = {stage.id for stage in ordered}
    stages = []
    for stage in ordered:
        inputs = list(stage.required_artifacts)
        for dependency, artifacts in stage.conditional_dependencies.items():
            if dependency in active:
                inputs.extend(artifacts)
        stages.append(PlannedStage(
            stage.id, stage.kind, stage.role, stage.dependencies_for(active),
            tuple(dict.fromkeys(inputs)), stage.outputs, stage.modifies_source, stage.output_contract,
        ))
    encoded = _dumps({"stages": [asdict(stage) for stage in stages], "skipped": [s.id for s in plan.skipped]})
    _read_plan(encoded)
    return encoded


# These identifiers have SDLC semantics even in plans built directly through the Python API.
_SDLC_STAGE_IDS = frozenset({"code-review", "quality-gate", "release-approval"})
_SDLC_ARTIFACTS = frozenset({"code-review-findings", "code-review-result", "quality-gate-evidence"})


def _classify_workflow(plan: Plan) -> str:
    stages = tuple(stage for group in plan.groups for stage in group) + plan.skipped
    declarations = [plan.workflow_contract, *(stage.workflow_contract for stage in stages)]
    for declaration in declarations:
        if declaration is not None and declaration not in (SDLC_CONTRACT, GENERIC_CONTRACT):
            raise RunStateError(f"Unknown workflow contract: {declaration!r}")

    sdlc = SDLC_CONTRACT in declarations or any(
        stage.id in _SDLC_STAGE_IDS
        or stage.role == "code-reviewer"
        or not _SDLC_ARTIFACTS.isdisjoint(stage.outputs)
        or not _SDLC_ARTIFACTS.isdisjoint(stage.required_artifacts)
        or any(not _SDLC_ARTIFACTS.isdisjoint(inputs) for inputs in stage.conditional_dependencies.values())
        for stage in stages
    )
    if sdlc and GENERIC_CONTRACT in declarations:
        raise RunStateError("Generic workflow declaration conflicts with the SDLC contract")
    return SDLC_CONTRACT if sdlc else GENERIC_CONTRACT


def _validate_new_sdlc_plan(stages: tuple[PlannedStage, ...], plan: Plan) -> None:
    for stage in (*stages, *plan.skipped):
        if (stage.id == "code-review") != (stage.role == "code-reviewer"):
            raise RunStateError("SDLC Code Review must use stage code-review with role code-reviewer")

    by_id = {stage.id: stage for stage in stages}
    review = by_id.get("code-review")
    if review is None:
        raise RunStateError("SDLC workflow requires an active code-review stage")
    if review.kind != "agent" or review.modifies_source:
        raise RunStateError("SDLC Code Review must be a read-only agent")

    integration = by_id.get("integration")
    handoff = {"code-review-diff", "integrated-revision"}
    if (
        integration is None or integration.kind != "deterministic_gate"
        or "integration" not in review.dependencies
        or not handoff.issubset(integration.outputs)
    ):
        raise RunStateError("SDLC code review requires Integration to produce code-review-diff and integrated-revision")
    if any(handoff.intersection(stage.outputs) for stage in stages if stage is not integration):
        raise RunStateError("Integration must be the sole producer of code-review-diff and integrated-revision")
    if not handoff.issubset(review.required_artifacts):
        raise RunStateError("SDLC code review must require code-review-diff and integrated-revision")


class RunStore:
    """Keep every run for one canonical project in a single SQLite database."""

    def __init__(self, project_root: Path):
        try:
            self.project_root = Path(project_root).resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise RunStateError(f"Invalid project root {project_root}: {exc}") from exc
        if not self.project_root.is_dir():
            raise RunStateError(f"Project root is not a directory: {self.project_root}")
        self._directory = self.project_root / ".harness"
        self.database_path = self._directory / "runs.sqlite3"
        self._lock_path = self._directory / "project.lock"

    def _check_path(self, path: Path, *, directory: bool = False) -> None:
        mode = path.lstat().st_mode
        expected_type = stat.S_ISDIR if directory else stat.S_ISREG
        if not expected_type(mode) or (os.name == "posix" and mode & 0o077):
            raise RunStateError(f"Expected a private {'directory' if directory else 'file'}: {path}")

    @contextmanager
    def _project_lock(self, *, create: bool = False) -> Iterator[None]:
        if os.name != "posix":
            raise RunStateError("Project locking requires a local POSIX filesystem")
        try:
            if create:
                self._directory.mkdir(mode=0o700, exist_ok=True)
            self._check_path(self._directory, directory=True)
            fd = os.open(self._lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        except OSError as exc:
            raise RunStateError(f"Cannot open project lock {self._lock_path}: {exc}") from exc
        try:
            mode = os.fstat(fd).st_mode
            if not stat.S_ISREG(mode) or mode & 0o077:
                raise RunStateError(f"Expected a private lock file: {self._lock_path}")
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ProjectBusyError(f"Project is busy: {self.project_root}") from exc
            except OSError as exc:
                raise RunStateError(f"Cannot lock project {self.project_root}: {exc}") from exc
            yield
        finally:
            os.close(fd)

    @contextmanager
    def _database(self, *, write: bool = False, create: bool = False) -> Iterator[sqlite3.Connection]:
        with ExitStack() as resources:
            try:
                self._check_path(self._directory, directory=True)
                new = create and not os.path.lexists(self.database_path)
                if new:
                    for suffix in ("-journal", "-wal", "-shm"):
                        if os.path.lexists(f"{self.database_path}{suffix}"):
                            raise RunStateError(f"Missing database with recovery files present: {self.database_path}")
                    fd = os.open(self.database_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                    os.close(fd)
                self._check_path(self.database_path)
                if write and not new:
                    # SQLite can recover a rollback journal when opened for writing.
                    # Check the version read-only before allowing that on existing state.
                    with closing(sqlite3.connect(f"{self.database_path.as_uri()}?mode=ro", uri=True, timeout=0)) as probe:
                        _validate_version(probe)
                mode = "rw" if write else "ro"
                uri = f"{self.database_path.as_uri()}?mode={mode}"
                db = resources.enter_context(closing(sqlite3.connect(uri, uri=True, timeout=0)))
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA foreign_keys = ON")
                db.execute("BEGIN")
                if new:
                    for statement in _SCHEMA.values():
                        db.execute(statement)
                    db.execute("INSERT INTO project VALUES (1, ?)", (str(self.project_root),))
                    db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
                self._validate_database(db)
                if write:
                    db.commit()  # Keep external work outside SQLite transactions.
            except (OSError, sqlite3.Error, ValueError, KeyError, RecursionError) as exc:
                raise RunStateError(f"Cannot use state database {self.database_path}: {exc}") from exc
            try:
                yield db
            except sqlite3.Error as exc:
                raise RunStateError(f"Cannot use state database {self.database_path}: {exc}") from exc

    def _validate_database(self, db: sqlite3.Connection) -> None:
        _validate_version(db)
        if [row[0] for row in db.execute("PRAGMA integrity_check")] != ["ok"]:
            raise ValueError("SQLite integrity check failed")
        schema = dict(db.execute("SELECT name, sql FROM sqlite_schema WHERE sql IS NOT NULL"))
        if schema != _SCHEMA or db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("invalid run state schema or references")
        root = db.execute("SELECT root FROM project WHERE singleton = 1").fetchone()
        if root is None or root["root"] != str(self.project_root):
            raise ValueError(f"state belongs to a different or missing project root; expected {self.project_root}")
        in_progress = 0
        for row in db.execute("SELECT * FROM runs"):
            run = self._snapshot(db, row)
            in_progress += sum(stage.status is StageStatus.IN_PROGRESS for stage in run.stages.values())
        if in_progress > 1:
            raise ValueError("more than one in-progress attempt in project state")

    def _snapshot(self, db: sqlite3.Connection, row: sqlite3.Row) -> RunSnapshot:
        plan, skipped = _read_plan(row["plan"])
        mapping = _object(_loads(row["artifact_mapping"]))
        refs = _strings(_loads(row["change_refs"]))
        stages = {}
        planned = {stage.id: stage for stage in plan}
        for record in db.execute("SELECT * FROM stages WHERE run_id = ?", (row["id"],)):
            stage = planned[record["stage_id"]]
            status = StageStatus(record["status"])
            attempt_id = record["attempt_id"]
            started_order = record["started_order"]
            evidence = _object(_loads(record["evidence"]))
            resolution = _object(_loads(record["resolution"])) if record["resolution"] is not None else None
            if stage.kind == "approval":
                approval = StageRecord(status, attempt_id, evidence, resolution, started_order)
                _validate_approval_record(row["id"], stage, approval)
                stages[stage.id] = approval
                continue
            if status is StageStatus.PENDING:
                if started_order is not None or attempt_id is not None or evidence or resolution is not None:
                    raise ValueError("pending stage has attempt data")
                stages[stage.id] = StageRecord(status, None, evidence)
                continue
            _validate_artifact_records(evidence["inputs"], stage.required_artifacts)
            if "gate_invalidation" in evidence:
                invalidation = _object(evidence["gate_invalidation"])
                if (
                    stage.kind != "deterministic_gate" or status is not StageStatus.SUCCEEDED
                    or not isinstance(invalidation.get("reason"), str) or not invalidation["reason"]
                    or not isinstance(invalidation.get("recorded_at"), str)
                    or datetime.fromisoformat(invalidation["recorded_at"]).tzinfo is None
                ):
                    raise ValueError("invalid deterministic gate invalidation")
            if not attempt_id or status is StageStatus.REJECTED:
                raise ValueError("attempted stage is missing its attempt ID")
            _validate_outcome(stage, status, evidence)
            if "starting_outputs" in evidence:
                starting = _object(evidence["starting_outputs"])
                if not starting.keys() <= set(stage.outputs) or not all(
                    _valid_file_records(files, allow_missing=True) for files in starting.values()
                ):
                    raise ValueError("invalid starting output evidence")
            if status is StageStatus.IN_PROGRESS and (
                row["stopped"] or resolution is not None
                or evidence.keys() - {"inputs", "starting_outputs", "gate_pass", "review_publication"}
            ):
                raise ValueError("invalid in-progress attempt")
            if "gate_pass" in evidence:
                if stage.kind != "deterministic_gate" or status not in (
                    StageStatus.IN_PROGRESS, StageStatus.SUCCEEDED, StageStatus.STOPPED,
                ):
                    raise ValueError("unexpected gate pass")
                _gate_pass(evidence["gate_pass"], stage, attempt_id, allow_legacy=True)
            if "review_publication" in evidence:
                if stage.output_contract != REVIEW_RESPONSE or status not in (
                    StageStatus.IN_PROGRESS, StageStatus.SUCCEEDED, StageStatus.STOPPED,
                ):
                    raise ValueError("unexpected review publication")
                publication = _validate_artifact_records(evidence["review_publication"], stage.outputs)
                starting = evidence.get("starting_outputs", {})
                if set(starting) != set(publication) or any(
                    item["kind"] != "files" or len(item["files"]) != 1
                    or starting[name] != dict.fromkeys(item["files"])
                    for name, item in publication.items()
                ):
                    raise ValueError("invalid review publication paths")
            if status is StageStatus.SUCCEEDED:
                outputs = _validate_artifact_records(evidence["artifacts"], stage.outputs)
                if stage.kind == "deterministic_gate" and _gate_pass(
                    evidence["gate_pass"], stage, attempt_id, allow_legacy=True,
                ) != outputs:
                    raise ValueError("saved gate pass differs from output evidence")
                if stage.output_contract == REVIEW_RESPONSE and evidence.get("review_publication") != outputs:
                    raise ValueError("saved review publication differs from output evidence")
            if resolution is not None:
                operator = resolution.get("operator")
                recorded_at = resolution.get("recorded_at")
                if (
                    status not in (StageStatus.SUCCEEDED, StageStatus.STOPPED) or "execution" in evidence
                    or not _nonblank(operator)
                    or resolution.get("prior_work_stopped") is not True
                    or not isinstance(recorded_at, str)
                    or datetime.fromisoformat(recorded_at).tzinfo is None
                ):
                    raise ValueError("invalid interruption resolution")
            if status is StageStatus.STOPPED and (
                resolution is None or evidence.keys() - {"inputs", "starting_outputs", "gate_pass", "review_publication"}
            ):
                raise ValueError("invalid stopped attempt")
            stages[stage.id] = StageRecord(status, attempt_id, evidence, resolution, started_order)
        if not row["id"] or set(stages) != {stage.id for stage in plan}:
            raise ValueError("stage records do not match the saved run")
        if sum(stage.status is StageStatus.STOPPED for stage in stages.values()) != row["stopped"]:
            raise ValueError("run status does not match its stopped attempt")
        prior_succeeded = True
        for order, stage in enumerate(plan, 1):
            record = stages[stage.id]
            if record.status is not StageStatus.PENDING and (
                not prior_succeeded or record.started_order != order
            ):
                raise ValueError(f"invalid execution order for stage {stage.id!r}")
            if "pending_approval" in record.evidence and not prior_succeeded:
                raise ValueError(f"invalid pending decision order for stage {stage.id!r}")
            prior_succeeded = prior_succeeded and record.status is StageStatus.SUCCEEDED
        run = RunSnapshot(
            row["id"], self.project_root, plan, skipped, mapping, refs, stages, bool(row["stopped"]),
        )
        pending = {stage.id for stage in plan if "pending_approval" in stages[stage.id].evidence}
        if pending:
            for stage in plan:
                record = stages[stage.id]
                if record.status is not StageStatus.PENDING or stage.id in pending:
                    if any(item.id in pending for item in run.prerequisites(stage)):
                        raise ValueError(f"stage {stage.id!r} started with a pending approval")
        return run

    def _run(self, db: sqlite3.Connection, run_id: str) -> RunSnapshot:
        row = db.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        if row is None:
            raise RunStateError(f"Unknown run {run_id!r} in project {self.project_root}")
        return self._snapshot(db, row)

    def create(
        self, plan: Plan, *, artifact_mapping: Mapping[str, object], change_refs: Sequence[str] = (),
    ) -> RunSnapshot:
        workflow_contract = _classify_workflow(plan)
        encoded_plan = _save_plan(plan)
        stages, _ = _read_plan(encoded_plan)
        if workflow_contract == SDLC_CONTRACT:
            _validate_new_sdlc_plan(stages, plan)
        encoded_mapping = _dumps(dict(artifact_mapping))
        refs = list(change_refs)
        _strings(refs)
        run_id = uuid4().hex
        with self._project_lock(create=True), self._database(write=True, create=True) as db:
            with db:
                db.execute(
                    "INSERT INTO runs (id, plan, artifact_mapping, change_refs) VALUES (?, ?, ?, ?)",
                    (run_id, encoded_plan, encoded_mapping, _dumps(refs)),
                )
                db.executemany(
                    "INSERT INTO stages (run_id, stage_id, status) VALUES (?, ?, ?)",
                    [(run_id, stage.id, StageStatus.PENDING) for stage in stages],
                )
            return self._run(db, run_id)

    def inspect(self, run_id: str) -> RunSnapshot:
        with self._database() as db:
            return self._run(db, run_id)

    @contextmanager
    def execution(self, run_id: str) -> Iterator["RunExecution"]:
        """Hold the project lock while the caller checks and records one attempt."""
        with self._project_lock(), self._database(write=True) as db:
            run = self._run(db, run_id)
            pending = db.execute(
                "SELECT run_id, stage_id, attempt_id FROM stages WHERE status = ?",
                (StageStatus.IN_PROGRESS,),
            ).fetchone()
            if pending:
                raise InterruptedAttemptError(
                    f"Project {self.project_root} has unresolved attempt {pending['attempt_id']} "
                    f"for run {pending['run_id']}, stage {pending['stage_id']}"
                )
            if run.stopped:
                raise RunStateError(f"Run {run_id} is stopped")
            yield RunExecution(db, run)

    def resolve_interrupted(
        self,
        run_id: str,
        stage_id: str,
        *,
        attempt_id: str,
        operator: str,
        prior_work_stopped: bool,
        evidence: Mapping[str, object] | None = None,
        stop_run: bool = False,
    ) -> RunSnapshot:
        """Record verified completion or stop the run after operator review."""
        if prior_work_stopped is not True or not _nonblank(operator):
            raise RunStateError("The operator must confirm that prior work has stopped")
        if type(stop_run) is not bool:
            raise RunStateError("Stopping an interrupted run requires a boolean decision")
        if stop_run and evidence is not None:
            raise RunStateError("Choose either verified completion or stopping the run")
        resolution = _dumps({
            "operator": operator,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "prior_work_stopped": True,
        })
        with self._project_lock(), self._database(write=True) as db:
            run = self._run(db, run_id)
            record = run.stages.get(stage_id)
            if record is None or record.status is not StageStatus.IN_PROGRESS or record.attempt_id != attempt_id:
                raise RunStateError(f"No matching interrupted attempt for run {run_id}, stage {stage_id}")
            stage = run.require_next_stage(stage_id, StageStatus.IN_PROGRESS)
            verified = dict(record.evidence)
            if not stop_run:
                try:
                    _verify_gates(db, run, stage)
                    if not isinstance(evidence, Mapping) or set(evidence) != {"artifacts"}:
                        raise ValueError("Verified completion requires declared artifact evidence")
                    claimed = _validate_artifact_records(evidence["artifacts"], stage.outputs)
                    if stage.kind == "deterministic_gate":
                        trusted = _gate_pass(verified.get("gate_pass"), stage, attempt_id)
                        if trusted != claimed:
                            raise ValueError("Recovery evidence differs from the recorded trusted gate pass")
                    verified["artifacts"] = _verify_completion(
                        run, stage, attempt_id, verified, _output_revisions(claimed), claimed,
                    )
                except ValueError as exc:
                    raise RunStateError(f"Cannot recover {stage_id!r}: {exc}") from exc
            status = StageStatus.STOPPED if stop_run else StageStatus.SUCCEEDED
            with db:
                db.execute(
                    "UPDATE stages SET status = ?, evidence = ?, resolution = ? WHERE run_id = ? AND stage_id = ?",
                    (status, _dumps(verified), resolution, run_id, stage_id),
                )
                if stop_run:
                    db.execute("UPDATE runs SET stopped = 1 WHERE id = ?", (run_id,))
            return self._run(db, run_id)


class RunExecution:
    """Record one attempt while the caller holds the project lock."""

    def __init__(self, db: sqlite3.Connection, snapshot: RunSnapshot):
        self._db = db
        self.snapshot = snapshot
        self._stage: PlannedStage | None = None
        self._attempt_id: str | None = None
        self.inputs: dict[str, ArtifactEvidence] = {}
        self.output_paths: dict[str, tuple[Path, ...]] = {}
        self._evidence: dict[str, object] = {}
        self._finished = False

    def start(self, stage_id: str) -> str:
        from .stage_evidence import prepare_outputs, resolve_inputs

        if self._stage is not None or self._finished:
            raise RunStateError("This execution already started an attempt")
        stage = self.snapshot.require_next_stage(stage_id, StageStatus.PENDING)
        if stage.kind == "approval":
            raise RunStateError(f"Stage {stage_id!r} requires a human decision")
        self.verify_gates(stage)
        inputs = resolve_inputs(self.snapshot, stage, GitRevisions(self.snapshot.project_root))
        paths, starting = prepare_outputs(self.snapshot, stage, inputs)
        evidence = {"inputs": {name: asdict(item) for name, item in inputs.items()}, "starting_outputs": starting}
        attempt_id = uuid4().hex
        with self._db:
            result = self._db.execute(
                """UPDATE stages SET status = ?, attempt_id = ?, started_order = ?, evidence = ?
                   WHERE run_id = ? AND stage_id = ? AND status = ?""",
                (StageStatus.IN_PROGRESS, attempt_id, self.snapshot.plan.index(stage) + 1, _dumps(evidence),
                 self.snapshot.id, stage_id, StageStatus.PENDING),
            )
            if result.rowcount != 1:
                raise RunStateError(f"Stage {stage_id!r} is not pending in run {self.snapshot.id}")
        self._stage = stage
        self._attempt_id = attempt_id
        self.inputs = inputs
        self.output_paths = paths
        self._evidence = evidence
        return attempt_id

    def verify_gates(self, stage: PlannedStage | None) -> None:
        _verify_gates(self._db, self.snapshot, stage)

    def _require_approval(self, stage: PlannedStage, *, approved: bool) -> None:
        stage_id = stage.id
        if self._stage is not None or self._finished:
            raise RunStateError("This execution already recorded a transition")
        status = self.snapshot.stages[stage_id].status
        if status is StageStatus.PENDING:
            self.snapshot.require_next_stage(stage_id, status)
            return
        if status is not StageStatus.SUCCEEDED:
            raise RunStateError(f"Approval {stage_id!r} has already been rejected")
        for later in self.snapshot.plan[self.snapshot.plan.index(stage) + 1:]:
            record = self.snapshot.stages[later.id]
            if record.status is not StageStatus.PENDING or "pending_approval" in record.evidence:
                if stage in self.snapshot.prerequisites(later) or not approved:
                    raise RunStateError(f"Approval {stage_id!r} affects work that has already started. Create a new run")

    def review_approval(self, stage: PlannedStage) -> "ApprovalReview":
        return review_approval(self.snapshot, stage, self._db)

    def record_approval(
        self, stage_id: str, *, approved: bool, operator: str, review_id: str,
    ) -> dict[str, str]:
        """Record or reconcile a decision under the project lock."""
        from .approval_evidence import receipt_content, receipt_outputs
        from .stage_evidence import capture_outputs

        if type(approved) is not bool:
            raise RunStateError("Approval decision must be a boolean")
        if not all(_nonblank(value) for value in (stage_id, operator, review_id)):
            raise RunStateError("Approval requires a stage ID, operator and review ID")
        run = self.snapshot
        stage = next((item for item in run.plan if item.id == stage_id and item.kind == "approval"), None)
        if stage is None:
            raise RunStateError(f"Stage {stage_id!r} is unavailable for an approval decision")
        if run.stages[stage_id].status is StageStatus.PENDING:
            run.require_next_stage(stage_id, StageStatus.PENDING)
        review = self.review_approval(stage)
        self._require_approval(stage, approved=approved)
        if review.review_id != review_id:
            raise RunStateError(f"Approval {stage_id!r} review has changed. Inspect and review it again")

        inputs = {name: asdict(item) for name, item in review.inputs.items()}
        decision = {
            "decision": "approve" if approved else "reject",
            "operator": operator,
            "review_id": review_id,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        }
        record = run.stages[stage_id]
        pending = record.evidence.get("pending_approval")
        if pending is not None and (
            not approved or pending["approval"]["operator"] != operator or pending["approval"]["review_id"] != review_id
        ):
            raise RunStateError(f"Approval {stage_id!r} has a pending decision. Use its original action and review ID")

        artifacts = {}
        if approved:
            content = receipt_content(run.id, stage_id, review_id, inputs, operator)
            paths, artifacts = receipt_outputs(run, stage, review, content)
            if pending is None:
                pending = {"approval": decision, "inputs": inputs, "artifacts": artifacts, "receipt": content}
                _save_stage(self._db, run, stage_id, replace(record, evidence={**record.evidence, "pending_approval": pending}))
            elif (pending["inputs"], pending["artifacts"], pending["receipt"]) != (inputs, artifacts, content):
                raise ArtifactError(f"Approval {stage_id!r} pending evidence or receipt paths have changed")
            decision = pending["approval"]
            for files in paths.values():
                for path in files:
                    publish_file(path, pending["receipt"].encode())
            if self.review_approval(stage).review_id != review_id:
                raise ArtifactError(f"Approval {stage_id!r} review changed during publication")
            if capture_outputs(run, stage, {}, GitRevisions(run.project_root)) != artifacts:
                raise ArtifactError(f"Approval {stage_id!r} receipts changed during publication")

        saved = run.stages[stage_id].evidence
        history = list(saved.get("approval_history", []))
        if "approval" in saved:
            history.append({key: saved[key] for key in ("approval", "inputs", "artifacts", "approval_invalidation") if key in saved})
        evidence = {"approval": decision, "inputs": inputs, "artifacts": artifacts}
        if history:
            evidence["approval_history"] = history
        status = StageStatus.SUCCEEDED if approved else StageStatus.REJECTED
        _save_stage(self._db, run, stage_id, StageRecord(status, None, evidence, started_order=run.plan.index(stage) + 1))
        self._finished = True
        return decision

    def _record_gate_pass(
        self, revisions: Mapping[str, str], published: Mapping[str, ArtifactEvidence] | None = None,
    ) -> None:
        from .stage_evidence import artifact_binding

        stage = self._stage
        if stage is None or stage.kind != "deterministic_gate" or self._finished or "gate_pass" in self._evidence:
            raise RunStateError("This execution has no unrecorded deterministic gate result")
        assert self._attempt_id is not None
        bindings = {name: artifact_binding(self.snapshot, name) for name in stage.outputs}
        revision_names = {name for name, binding in bindings.items() if binding.kind == "revision"}
        if not isinstance(revisions, Mapping) or revisions.keys() != revision_names:
            raise ArtifactError("Trusted revision claims must match the declared revision outputs")
        published = {} if published is None else published
        if not isinstance(published, Mapping) or not all(
            name in bindings and bindings[name].kind == "files" and isinstance(item, ArtifactEvidence)
            for name, item in published.items()
        ):
            raise ArtifactError("Published evidence must reference declared file outputs")
        try:
            claimed = _validate_artifact_records(
                {name: asdict(item) for name, item in published.items()}, tuple(published),
            )
        except (TypeError, ValueError, RecursionError) as exc:
            raise ArtifactError(f"Invalid published output evidence: {exc}") from exc
        artifacts = _verify_completion(self.snapshot, stage, self._attempt_id, self._evidence, revisions)
        for name, item in claimed.items():
            if artifacts.get(name) != item:
                raise ArtifactError(f"Published output {name!r} differs from the trusted result")
        gate_pass = {"version": _GATE_PASS_VERSION, "attempt_id": self._attempt_id, "artifacts": artifacts}
        _gate_pass(gate_pass, stage, self._attempt_id)
        evidence = {**self._evidence, "gate_pass": gate_pass}
        self._write_outcome(StageStatus.IN_PROGRESS, evidence)
        self._evidence = evidence

    def _record_review_publication(self, published: Mapping[str, ArtifactEvidence]) -> None:
        stage = self._stage
        if (
            stage is None or stage.output_contract != REVIEW_RESPONSE or self._attempt_id is None
            or self._finished or "review_publication" in self._evidence
        ):
            raise RunStateError("This execution cannot record a review publication")
        claimed = {name: asdict(item) for name, item in published.items()}
        evidence = {**self._evidence, "review_publication": claimed}
        _verify_completion(self.snapshot, stage, self._attempt_id, evidence, {}, claimed)
        self._write_outcome(StageStatus.IN_PROGRESS, evidence)
        self._evidence = evidence

    def finish(self, status: StageStatus, evidence: Mapping[str, object]) -> None:
        stage = self._stage
        if stage is None or self._finished:
            raise RunStateError("This execution has no unfinished attempt")
        if type(status) is not StageStatus or status not in (
            StageStatus.SUCCEEDED, StageStatus.FAILED, StageStatus.TIMED_OUT,
        ):
            raise RunStateError(f"Invalid final attempt status: {status}")
        if not isinstance(evidence, Mapping) or evidence.keys() & {
            "artifacts", "inputs", "gate_pass", "gate_invalidation", "starting_outputs", "review_publication",
        }:
            raise RunStateError("Completion evidence is recorded by the run store")
        try:
            _validate_outcome(stage, status, evidence, writing=True)
        except ValueError as exc:
            raise RunStateError(str(exc)) from exc
        saved = {**evidence, **{key: self._evidence[key] for key in ("inputs", "starting_outputs")}}
        if status is StageStatus.SUCCEEDED:
            assert self._attempt_id is not None
            self.verify_gates(stage)
            claimed = None
            if stage.kind == "deterministic_gate":
                gate_pass = self._evidence.get("gate_pass")
                try:
                    claimed = _gate_pass(gate_pass, stage, self._attempt_id)
                except ValueError as exc:
                    raise ArtifactError(str(exc)) from exc
                saved["gate_pass"] = gate_pass
            if stage.output_contract == REVIEW_RESPONSE:
                saved["review_publication"] = self._evidence.get("review_publication")
            saved["artifacts"] = _verify_completion(
                self.snapshot, stage, self._attempt_id, self._evidence, _output_revisions(claimed or {}), claimed,
            )
        self._write_outcome(status, saved)
        self._finished = True

    def _write_outcome(self, status: StageStatus, evidence: Mapping[str, object]) -> None:
        assert self._stage is not None
        try:
            with self._db:
                result = self._db.execute(
                    """UPDATE stages SET status = ?, evidence = ?
                       WHERE run_id = ? AND stage_id = ? AND attempt_id = ? AND status = ?""",
                    (status, _dumps(dict(evidence)), self.snapshot.id, self._stage.id, self._attempt_id,
                     StageStatus.IN_PROGRESS),
                )
                if result.rowcount != 1:
                    raise RunStateError("The recorded in-progress attempt changed")
        except (sqlite3.Error, TypeError, ValueError, OverflowError, RecursionError) as exc:
            raise RunStateError(f"Cannot write attempt outcome for run {self.snapshot.id}: {exc}") from exc
