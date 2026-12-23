"""Trusted check handlers for the built-in SDLC gates."""

import json
from hashlib import sha256

from .artifacts import (
    ArtifactError, ArtifactEvidence, GitRevisions, publish_file, publish_new_file, require_distinct_files,
)
from .orchestration import CheckContext, CheckHandler, CheckResult
from .stage_evidence import REPORTS, artifact_binding, saved_report_passed


def _integration(context: CheckContext) -> CheckResult:
    diff_id = "code-review-diff"
    if (
        context.output_paths.get("integrated-revision") != ()
        or context.output_paths.keys() - {"integrated-revision", diff_id}
    ):
        raise ArtifactError("Bind integrated-revision as a revision artifact")
    source = context.inputs.get("source-baseline")
    if source is None or source.revision is None:
        raise ArtifactError("Integration requires a recorded source baseline commit")
    git = GitRevisions(context.project_root)
    baseline = git.verify(source.revision)
    revision = git.head(clean=True)
    implementations = {
        scope for scope in ("backend", "frontend")
        if any(stage.id == f"{scope}-implementation" for stage in context.run.plan)
    }
    if not implementations:
        if revision != baseline:
            raise ArtifactError("Without implementation, the candidate must equal the source baseline")
    else:
        changed = git.changed_paths(baseline, revision)
        for scope in sorted(implementations):
            for name in (f"{scope}-changes", f"{scope}-unit-tests"):
                evidence = context.inputs.get(name)
                if evidence is None or not evidence.files:
                    raise ArtifactError(f"Integration requires recorded file evidence for {name!r}")
                if name.endswith("-changes") and not evidence.files.keys() <= changed:
                    raise ArtifactError(f"Candidate lacks declared {name!r} changes from the source baseline")
                git.verify_tree_files(revision, name, evidence.files)
    published = {}
    if diff_id in context.output_paths:
        paths = context.output_paths[diff_id]
        binding = artifact_binding(context.run, diff_id)
        if len(paths) != 1 or binding.reuse_original:
            raise ArtifactError("Bind code-review-diff to one new, Git-ignored file")
        [path] = paths
        relative = path.relative_to(context.project_root)
        if binding.paths != (relative.as_posix(),) or "\\" in relative.as_posix():
            raise ArtifactError("code-review-diff uses a path alias or symbolic link")
        protected = tuple(
            other_path for name in context.run.artifact_mapping if name != diff_id
            for other_path in artifact_binding(context.run, name).resolve(context.project_root, name)
        )
        require_distinct_files({diff_id: paths}, protected=protected)
        if any(path in other.parents or other in path.parents for other in protected):
            raise ArtifactError("code-review-diff overlaps another artifact")
        git.require_ignored(relative)
        patch = git.tree_diff(baseline, revision)
        header = f"Baseline: {baseline}\nCandidate: {revision}\n\n".encode("ascii")
        content = header + (patch or b"No committed tree differences.\n")
        publish_new_file(context.project_root, relative, content)
        published[diff_id] = ArtifactEvidence("files", files={relative.as_posix(): sha256(content).hexdigest()})
    return CheckResult(True, revisions={"integrated-revision": revision}, published=published)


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
