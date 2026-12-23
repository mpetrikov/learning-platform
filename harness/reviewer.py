"""Validate and publish the supervised reviewer response independently of its backend."""

import json
import stat
from collections.abc import Mapping
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING
from unicodedata import normalize

from .artifacts import ArtifactError, ArtifactEvidence, GitRevisions, publish_new_file, require_distinct_files
from .stage_evidence import artifact_binding, report_template, resolve_inputs

if TYPE_CHECKING:
    from .run_state import PlannedStage, RunSnapshot


def response_template(stage_id: str, attempt_id: str, revision: str) -> dict[str, str | dict]:
    result = f"{stage_id}-result"
    return {
        f"{stage_id}-findings": "Nonempty Markdown findings, including blockers or scope limits",
        result: report_template(result, stage_id, attempt_id, revision),
    }


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ArtifactError("Reviewer response contains a duplicate JSON key")
        result[key] = value
    return result


def _response_bytes(text: str, stage_id: str, attempt_id: str, revision: str) -> dict[str, bytes]:
    try:
        response = json.loads(text, object_pairs_hook=_unique_object)
    except (ValueError, RecursionError) as exc:
        raise ArtifactError("Reviewer response must be one JSON object with unique keys") from exc
    findings_id, result_id = f"{stage_id}-findings", f"{stage_id}-result"
    if not isinstance(response, dict) or response.keys() != {findings_id, result_id}:
        raise ArtifactError("Reviewer response must contain exactly the stage's findings and result artifacts")
    findings, report = response[findings_id], response[result_id]
    if not isinstance(findings, str) or not findings.strip() or "\0" in findings:
        raise ArtifactError("Reviewer findings must be nonempty Markdown text")
    expected = report_template(result_id, stage_id, attempt_id, revision)
    if not isinstance(report, dict) or report.keys() != expected.keys() or type(report["passed"]) is not bool:
        raise ArtifactError("Reviewer result must match the report schema and include a boolean passed")
    if any(report[field] != value for field, value in expected.items() if field != "passed"):
        raise ArtifactError("Reviewer result has a mismatched artifact, stage, attempt or revision")
    try:
        return {findings_id: findings.encode("utf-8"), result_id: (json.dumps(report) + "\n").encode("utf-8")}
    except UnicodeError as exc:
        raise ArtifactError("Reviewer findings must be valid UTF-8 text") from exc


def review_destinations(run: "RunSnapshot", stage: "PlannedStage", *, fresh: bool) -> dict[str, tuple[Path, ...]]:
    root = run.project_root
    paths = {}
    for name in stage.outputs:
        binding = artifact_binding(run, name)
        if binding.kind != "files" or len(binding.paths) != 1 or binding.reuse_original:
            raise ArtifactError(f"Bind review output {name!r} to one generated file")
        [raw] = binding.paths
        relative = Path(raw)
        [path] = binding.resolve(root, name)
        if (
            raw != relative.as_posix() or "\\" in raw or path != root / relative
            or relative.parts[0].casefold() in {".git", ".harness"}
        ):
            raise ArtifactError(f"Review output {name!r} uses a path alias or symbolic link")
        current = root
        for part in relative.parts:
            current /= part
            try:
                info = current.lstat()
            except FileNotFoundError:
                if fresh:
                    break
                raise ArtifactError(f"Review output {name!r} is missing") from None
            except OSError as exc:
                raise ArtifactError(f"Cannot validate review output {name!r}: {exc}") from exc
            if current == path:
                if fresh or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise ArtifactError(f"Review output {name!r} must be a fresh, unaliased file")
            elif not stat.S_ISDIR(info.st_mode):
                raise ArtifactError(f"Review output {name!r} has a non-directory or symbolic-link parent")
        paths[name] = (path,)

    protected = tuple(
        path for name in run.artifact_mapping if name not in paths
        for path in artifact_binding(run, name).resolve(root, name)
    )
    require_distinct_files(paths, protected=protected)
    outputs = tuple(path for (path,) in paths.values())
    keys = [tuple(normalize("NFC", part.casefold()) for part in path.relative_to(root).parts)
            for path in (*outputs, *protected)]
    for index, path in enumerate(outputs):
        key = keys[index]
        if any(other[:len(key)] == key or key[:len(other)] == other
               for other in (*keys[:index], *keys[index + 1:])):
            raise ArtifactError(f"Review output {path.relative_to(root)} overlaps another artifact")
        if fresh:
            GitRevisions(root).require_ignored(path.relative_to(root))
    return paths


def publish_review_response(
    run: "RunSnapshot", stage: "PlannedStage", attempt_id: str, text: str,
    inputs: Mapping[str, ArtifactEvidence], paths: Mapping[str, tuple[Path, ...]],
) -> dict[str, ArtifactEvidence]:
    revision = inputs["integrated-revision"].revision
    assert revision is not None
    contents = _response_bytes(text, stage.id, attempt_id, revision)
    if resolve_inputs(run, stage, GitRevisions(run.project_root)) != inputs:
        raise ArtifactError("Reviewer inputs changed after the attempt started")
    if review_destinations(run, stage, fresh=True) != paths:
        raise ArtifactError("Reviewer output paths changed after the attempt started")
    published = {}
    for name, content in contents.items():
        [path] = paths[name]
        relative = path.relative_to(run.project_root)
        publish_new_file(run.project_root, relative, content)
        published[name] = ArtifactEvidence("files", files={relative.as_posix(): sha256(content).hexdigest()})
    return published
