"""Trusted check handlers for the built-in SDLC gates."""

import json

from .artifacts import ArtifactError, GitRevisions
from .orchestration import CheckContext, CheckHandler, CheckResult


def _integration(context: CheckContext) -> CheckResult:
    if context.output_paths != {"integrated-revision": ()}:
        raise ArtifactError("Bind integrated-revision as a revision artifact")
    revision = GitRevisions(context.project_root).head(clean=True)
    return CheckResult(True, revisions={"integrated-revision": revision})


def _quality_gate(context: CheckContext) -> CheckResult:
    evidence = context.inputs.get("integrated-revision")
    if evidence is None or evidence.revision is None:
        raise ArtifactError("Quality verification requires integrated revision evidence")
    revision = evidence.revision
    required = {"test-results", "code-review-result"}
    applicable = required | (context.inputs.keys() & {"design-review-result", "security-review-result"})
    for name in sorted(applicable):
        result = context.inputs.get(name)
        if result is None or result.files is None or len(result.files) != 1:
            raise ArtifactError(f"Bind {name!r} to one JSON check result")
        path = context.project_root / next(iter(result.files))
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError) as exc:
            raise ArtifactError(f"Cannot read check result {name!r}: {exc}") from exc
        if not isinstance(record, dict) or record.get("passed") is not True or record.get("revision") != revision:
            return CheckResult(False, f"{name} does not confirm a pass for the integrated revision")
    paths = context.output_paths.get("quality-gate-evidence", ())
    if len(paths) != 1:
        raise ArtifactError("Bind quality-gate-evidence to one output file")
    path = paths[0]
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"passed": True, "revision": revision, "checks": sorted(applicable)}) + "\n",
            encoding="utf-8",
        )
    except OSError as exc:
        raise ArtifactError(f"Cannot write quality gate evidence: {exc}") from exc
    return CheckResult(True)


SDLC_CHECKS: dict[str, CheckHandler] = {"integration": _integration, "quality-gate": _quality_gate}
