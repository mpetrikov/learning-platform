"""Trusted check handlers for the built-in SDLC gates."""

import json
from hashlib import sha256

from .artifacts import ArtifactError, ArtifactEvidence, GitRevisions, publish_file
from .orchestration import CheckContext, CheckHandler, CheckResult
from .stage_evidence import REPORTS, saved_report_passed


def _integration(context: CheckContext) -> CheckResult:
    if context.output_paths != {"integrated-revision": ()}:
        raise ArtifactError("Bind integrated-revision as a revision artifact")
    source = context.inputs.get("source-baseline")
    if source is None or source.revision is None:
        raise ArtifactError("Integration requires a recorded source baseline commit")
    git = GitRevisions(context.project_root)
    revision = git.head(clean=True)
    implementations = {
        scope for scope in ("backend", "frontend")
        if any(stage.id == f"{scope}-implementation" for stage in context.run.plan)
    }
    if not implementations:
        if revision != source.revision:
            raise ArtifactError("Without implementation, the candidate must equal the source baseline")
    else:
        changed = git.changed_paths(source.revision, revision)
        for scope in sorted(implementations):
            for name in (f"{scope}-changes", f"{scope}-unit-tests"):
                evidence = context.inputs.get(name)
                if evidence is None or not evidence.files:
                    raise ArtifactError(f"Integration requires recorded file evidence for {name!r}")
                if name.endswith("-changes") and not evidence.files.keys() <= changed:
                    raise ArtifactError(f"Candidate lacks declared {name!r} changes from the source baseline")
                git.verify_tree_files(revision, name, evidence.files)
    return CheckResult(True, revisions={"integrated-revision": revision})


def _quality_gate(context: CheckContext) -> CheckResult:
    evidence = context.inputs.get("integrated-revision")
    if evidence is None or evidence.revision is None:
        raise ArtifactError("Quality verification requires integrated revision evidence")
    revision = evidence.revision
    required = {"test-results", "code-review-result"}
    applicable = required | {
        artifact for stage in context.run.plan for artifact in stage.outputs if artifact in REPORTS
    }
    for name in sorted(applicable):
        result = context.inputs.get(name)
        if result is None:
            raise ArtifactError(f"Quality verification requires report {name!r}")
        if not saved_report_passed(context.run, name, result, revision):
            return CheckResult(False, f"{name} does not confirm a pass for the integrated revision")
    paths = context.output_paths.get("quality-gate-evidence", ())
    if len(paths) != 1:
        raise ArtifactError("Bind quality-gate-evidence to one output file")
    path = paths[0]
    content = (json.dumps({
        "passed": True, "revision": revision, "checks": sorted(applicable), "attempt_id": context.attempt_id,
    }) + "\n").encode()
    publish_file(path, content)
    relative = path.relative_to(context.project_root).as_posix()
    evidence = ArtifactEvidence("files", files={relative: sha256(content).hexdigest()})
    return CheckResult(True, published={"quality-gate-evidence": evidence})


SDLC_CHECKS: dict[str, CheckHandler] = {"integration": _integration, "quality-gate": _quality_gate}
