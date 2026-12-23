import json
import os
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing
from dataclasses import asdict, replace
from pathlib import Path
from unittest.mock import Mock, patch

from harness.artifacts import ArtifactError, capture_files, publish_file
from harness.checks import SDLC_CHECKS
from harness.execution import ExecutionResult, ExecutionStatus
from harness.orchestration import AdvanceStatus, SequentialOrchestrator, decide_approval, inspect_approval
from harness.run_state import RunExecution, RunStateError, RunStore, StageStatus
from harness.tests.test_orchestration import files, plan, stage


REPORT_STAGES = {
    "testing": "test-results",
    "code-review": "code-review-result",
    "design-review": "design-review-result",
    "security-review": "security-review-result",
}
REVISION = {"kind": "revision"}


@unittest.skipUnless(os.name == "posix", "orchestration requires POSIX project locks")
class GateProvenanceTests(unittest.TestCase):
    def new_project(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = RunStore(self.root)
        self.adapter = Mock()
        self.adapter.execute.return_value = ExecutionResult(ExecutionStatus.SUCCESS, 0.1)
        self.runner = SequentialOrchestrator(self.store, self.adapter, checks=SDLC_CHECKS)
        self.git("init", "-q")
        (self.root / ".gitignore").write_text(".harness/\nrecords/\n")
        self.git("add", ".gitignore")
        self.git("commit", "-qm", "Baseline")
        self.baseline = self.git("rev-parse", "HEAD")
        (self.root / "records").mkdir()

    def git(self, *args):
        return subprocess.run(
            ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
             "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args],
            cwd=self.root, capture_output=True, text=True, check=True, timeout=10,
        ).stdout.strip()

    def completed(self, run, name):
        result = self.runner.advance(run.id)
        self.assertEqual(result.stage_id, name)
        self.assertIs(result.status, AdvanceStatus.COMPLETED, result.diagnostics)

    def create_candidate_run(self, *, implementation=False, diff=None):
        stages = [stage("baseline", inputs=("source-baseline",))]
        mapping = {"source-baseline": REVISION, "integrated-revision": REVISION}
        inputs = ["source-baseline"]
        if implementation:
            for scope in ("backend", "frontend"):
                outputs = tuple(f"{scope}-{name}" for name in ("changes", "unit-tests", "check-results"))
                stages.append(stage(f"{scope}-implementation", inputs=("source-baseline",), outputs=outputs,
                                    dependencies=("baseline",)))
                mapping.update({name: files(f"records/{name}") for name in outputs})
                inputs.extend(outputs)
        outputs = ("integrated-revision",)
        if diff is not None:
            outputs += ("code-review-diff",)
            mapping["code-review-diff"] = files(diff)
        stages.append(stage("integration", "deterministic_gate", inputs=inputs, outputs=outputs,
                            dependencies=tuple(item.id for item in stages)))
        stages.append(stage("review", inputs=outputs, dependencies=("integration",)))
        stages.append(stage("qa", inputs=("integrated-revision",), dependencies=("integration", "review")))
        run = self.store.create(plan(*stages), artifact_mapping=mapping)
        self.completed(run, "baseline")
        if implementation:
            self.adapter.execute.side_effect = self.write_outputs
            self.completed(run, "backend-implementation")
            self.completed(run, "frontend-implementation")
        return run

    def test_indirect_dependent_recovery_and_completion_require_the_integrated_checkout(self):
        self.new_project()
        notes = self.root / "source-notes"
        notes.write_text("Candidate notes")
        self.git("add", "source-notes")
        self.git("commit", "-qm", "Record candidate notes")
        self.baseline = self.git("rev-parse", "HEAD")
        run = self.store.create(plan(
            stage("baseline", inputs=("source-baseline",)),
            stage("integration", "deterministic_gate", inputs=("source-baseline", "notes"),
                  outputs=("integrated-revision",), dependencies=("baseline",)),
            stage("review", inputs=("integrated-revision",), dependencies=("integration",)),
            stage("indirect", dependencies=("review",)),
        ), artifact_mapping={"source-baseline": REVISION, "integrated-revision": REVISION,
                             "notes": files("source-notes")})
        for name in ("baseline", "integration", "review"):
            self.completed(run, name)
        ready = self.store.inspect(run.id)
        self.adapter.execute.reset_mock()
        notes.write_text("Notes at another commit")
        self.git("commit", "-qam", "Different clean revision")
        drifted = self.git("rev-parse", "HEAD")
        blocked = self.runner.advance(run.id)
        self.assertIs(blocked.status, AdvanceStatus.BLOCKED)
        self.assertIn("does not match the checked-out revision", blocked.diagnostics)
        self.assertEqual(self.store.inspect(run.id), ready)

        self.git("checkout", "-q", "--detach", self.baseline)
        with self.store.execution(run.id) as execution:
            attempt = execution.start("indirect")
        dirty = self.root / "untracked"
        dirty.touch()

        def recover():
            return self.store.resolve_interrupted(run.id, "indirect", attempt_id=attempt, operator="operator",
                                                  prior_work_stopped=True, evidence={"artifacts": {}})

        with self.assertRaisesRegex(RunStateError, "requires a clean Git checkout"):
            recover()
        self.assertIs(self.store.inspect(run.id).stages["indirect"].status, StageStatus.IN_PROGRESS)
        dirty.unlink()
        self.assertIs(recover().stages["indirect"].status, StageStatus.SUCCEEDED)
        completed = self.store.inspect(run.id)
        self.git("checkout", "-q", "--detach", drifted)
        self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.BLOCKED)
        self.assertEqual(self.store.inspect(run.id), completed)
        self.git("checkout", "-q", "--detach", self.baseline)
        self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.RUN_COMPLETE)
        self.adapter.execute.assert_not_called()

    def write_outputs(self, request):
        message = json.loads(request.prompt.split("\n\n", 1)[1])
        for name, paths in message["expected_file_outputs"].items():
            for path in paths:
                (request.cwd / path).write_bytes(b"\x00" + name.encode() + b"\r\n")
        return self.adapter.execute.return_value

    def commit_implementation(self, *, include_frontend_tests=True):
        paths = ["backend-changes", "backend-unit-tests", "frontend-changes"]
        if include_frontend_tests:
            paths.append("frontend-unit-tests")
        self.git("add", "-f", *(f"records/{name}" for name in paths))
        self.git("commit", "-qm", "Candidate")
        return self.git("rev-parse", "HEAD")

    def test_baseline_only_integration_requires_the_original_checkout(self):
        for changed in (False, True):
            with self.subTest(changed=changed):
                self.new_project()
                run = self.create_candidate_run()
                if changed:
                    self.git("commit", "--allow-empty", "-qm", "Different clean commit")
                    result = self.runner.advance(run.id)
                    self.assertIs(result.status, AdvanceStatus.FAILED)
                    self.assertIn("equal the source baseline", result.diagnostics)
                    self.assertNotIn("artifacts", self.store.inspect(run.id).stages["integration"].evidence)
                else:
                    self.completed(run, "integration")
                    self.assertEqual(self.store.inspect(run.id).stages["integration"].evidence["artifacts"]
                                     ["integrated-revision"]["revision"], self.baseline)

    def test_integration_rejects_unrelated_commit_with_the_same_tree(self):
        self.new_project()
        run = self.create_candidate_run(implementation=True, diff="records/review.diff")
        self.commit_implementation()
        unrelated = self.git("commit-tree", "HEAD^{tree}", "-m", "Unrelated root")
        self.git("checkout", "-q", "--detach", unrelated)
        result = self.runner.advance(run.id)
        self.assertIs(result.status, AdvanceStatus.FAILED)
        self.assertIn("descend from the source baseline", result.diagnostics)
        self.assertFalse((self.root / "records/review.diff").exists())

    def test_integration_rejects_candidate_missing_one_scopes_tests(self):
        self.new_project()
        run = self.create_candidate_run(implementation=True)
        self.commit_implementation(include_frontend_tests=False)
        result = self.runner.advance(run.id)
        self.assertIs(result.status, AdvanceStatus.FAILED)
        self.assertIn("lacks committed file 'records/frontend-unit-tests'", result.diagnostics)
        self.assertTrue((self.root / "records/frontend-unit-tests").is_file())

    def test_integration_rejects_committed_source_different_from_worktree_evidence(self):
        self.new_project()
        run = self.create_candidate_run(implementation=True)
        source = self.root / "records/backend-changes"
        original = source.read_bytes()
        source.write_bytes(b"Not the recorded implementation")
        self.git("add", "-f", "records/backend-changes")
        self.commit_implementation()
        self.git("update-index", "--assume-unchanged", "records/backend-changes")
        source.write_bytes(original)
        result = self.runner.advance(run.id)
        self.assertIs(result.status, AdvanceStatus.FAILED)
        self.assertIn("differs from recorded 'backend-changes' evidence", result.diagnostics)

    def test_integration_passes_both_scopes_and_supplies_the_same_commit(self):
        self.new_project()
        run = self.create_candidate_run(implementation=True)
        revision = self.commit_implementation()
        self.completed(run, "integration")
        for name in ("review", "qa"):
            self.completed(run, name)
            message = json.loads(self.adapter.execute.call_args.args[0].prompt.split("\n\n", 1)[1])
            self.assertEqual(message["original_inputs"]["integrated-revision"], revision)

    def test_review_diff_covers_the_full_committed_range(self):
        self.new_project()
        for name in ("deleted.txt", "renamed.txt", "modified.txt"):
            (self.root / name).write_text(f"Baseline {name}\n")
        self.git("add", ".")
        self.git("commit", "-qm", "Baseline sources")
        baseline = self.git("rev-parse", "HEAD")
        run = self.create_candidate_run(implementation=True, diff="records/review.diff")
        self.git("rm", "deleted.txt")
        self.git("mv", "renamed.txt", "moved.txt")
        (self.root / "modified.txt").write_text("Committed change\n")
        self.git("add", "modified.txt")
        self.git("commit", "-qm", "Update baseline sources")
        candidate = self.commit_implementation()
        self.git("config", "diff.renames", "true")
        self.git("config", "diff.noprefix", "true")
        self.git("config", "diff.external", "false")
        self.git("update-index", "--assume-unchanged", "modified.txt")
        (self.root / "modified.txt").write_text("Uncommitted change\n")
        self.completed(run, "integration")

        diff = (self.root / "records/review.diff").read_bytes()
        self.assertTrue(diff.startswith(f"Baseline: {baseline}\nCandidate: {candidate}\n\n".encode()))
        for line in (
            b"diff --git a/deleted.txt b/deleted.txt\ndeleted file mode",
            b"diff --git a/renamed.txt b/renamed.txt\ndeleted file mode",
            b"diff --git a/moved.txt b/moved.txt\nnew file mode",
            b"-Baseline modified.txt\n+Committed change",
            b"diff --git a/records/frontend-unit-tests b/records/frontend-unit-tests",
            b"GIT binary patch",
        ):
            self.assertIn(line, diff)
        self.assertNotIn(b"Uncommitted change", diff)
        self.completed(run, "review")
        message = json.loads(self.adapter.execute.call_args.args[0].prompt.split("\n\n", 1)[1])
        self.assertEqual(message["original_inputs"], {
            "integrated-revision": candidate, "code-review-diff": ["records/review.diff"],
        })

    def test_review_diff_rejects_a_recorded_baseline_that_is_not_a_commit(self):
        self.new_project()
        run = self.create_candidate_run(diff="records/review.diff")
        evidence = self.store.inspect(run.id).stages["baseline"].evidence
        evidence["inputs"]["source-baseline"]["revision"] = self.git("rev-parse", "HEAD^{tree}")
        with closing(sqlite3.connect(self.store.database_path)) as db, db:
            db.execute("UPDATE stages SET evidence = ? WHERE run_id = ? AND stage_id = 'baseline'",
                       (json.dumps(evidence), run.id))
        result = self.runner.advance(run.id)
        self.assertIs(result.status, AdvanceStatus.BLOCKED)
        self.assertIn("Git revision check failed", result.diagnostics)
        self.assertFalse((self.root / "records/review.diff").exists())

    def test_review_diff_requires_a_new_ignored_destination(self):
        for relative, existing in (("review.diff", False), ("records/review.diff", True)):
            with self.subTest(relative=relative):
                self.new_project()
                run = self.create_candidate_run(diff=relative)
                path = self.root / relative
                if existing:
                    path.write_text("Previous review diff")
                self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.FAILED)
                if existing:
                    self.assertEqual(path.read_text(), "Previous review diff")
                else:
                    self.assertFalse(path.exists())

    def test_changed_diff_invalidates_integration_even_after_restoring_bytes(self):
        self.new_project()
        run = self.create_candidate_run(diff="records/review.diff")
        self.completed(run, "integration")
        path = self.root / "records/review.diff"
        original = path.read_bytes()
        self.assertEqual(
            original,
            f"Baseline: {self.baseline}\nCandidate: {self.baseline}\n\nNo committed tree differences.\n".encode(),
        )
        self.adapter.execute.reset_mock()
        path.write_bytes(original + b"Changed diff\n")
        result = self.runner.advance(run.id)
        self.assertIs(result.status, AdvanceStatus.BLOCKED)
        self.assertIn("Gate 'integration' is stale", result.diagnostics)
        path.write_bytes(original)
        self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.BLOCKED)
        self.adapter.execute.assert_not_called()

    def test_candidate_revision_mismatch_blocks_review_with_an_intact_diff(self):
        self.new_project()
        run = self.create_candidate_run(diff="records/review.diff")
        self.completed(run, "integration")
        self.adapter.execute.reset_mock()
        self.git("commit", "--allow-empty", "-qm", "Different commit with the same tree")
        result = self.runner.advance(run.id)
        self.assertIs(result.status, AdvanceStatus.BLOCKED)
        self.assertIn("does not match the checked-out revision", result.diagnostics)
        self.adapter.execute.assert_not_called()
        self.git("checkout", "-q", "--detach", self.baseline)
        self.completed(run, "review")

    def test_integration_recovers_only_the_saved_diff_and_revision_without_replay(self):
        self.new_project()
        run = self.create_candidate_run(diff="records/review.diff")
        with patch.object(RunExecution, "finish", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.runner.advance(run.id)
        record = self.store.inspect(run.id).stages["integration"]
        self.assertIs(record.status, StageStatus.IN_PROGRESS)
        path = self.root / "records/review.diff"
        original = path.read_bytes()
        store = RunStore(self.root)

        def recover():
            return store.resolve_interrupted(
                run.id, "integration", attempt_id=record.attempt_id, operator="operator", prior_work_stopped=True,
                evidence={"artifacts": record.evidence["gate_pass"]["artifacts"]},
            )

        path.write_bytes(original + b"Changed diff")
        with self.assertRaisesRegex(RunStateError, "Output evidence differs"):
            recover()
        path.write_bytes(original)
        self.assertIs(recover().stages["integration"].status, StageStatus.SUCCEEDED)
        self.adapter.execute.assert_called_once()

    def create_quality_run(self, *, output="records/quality.json", bindings=None, indirect=False, approval=False):
        stages = [
            stage("integration", "deterministic_gate", inputs=("source-baseline",),
                  outputs=("integrated-revision", "code-review-diff")),
            stage("testing", inputs=("integrated-revision",), outputs=(REPORT_STAGES["testing"],),
                  dependencies=("integration",)),
            replace(stage("code-review", inputs=("integrated-revision", "code-review-diff"),
                          outputs=(REPORT_STAGES["code-review"],), dependencies=("integration",)),
                    role="code-reviewer"),
            *(stage(name, inputs=("integrated-revision",), outputs=(REPORT_STAGES[name],),
                     dependencies=("integration",)) for name in ("design-review", "security-review")),
            stage("quality-gate", "deterministic_gate",
                  inputs=("integrated-revision", *REPORT_STAGES.values()), outputs=("quality-gate-evidence",),
                  dependencies=tuple(REPORT_STAGES)),
        ]
        if indirect:
            stages.append(stage("prepare-release", dependencies=("quality-gate",)))
        release_outputs = ("verified-release-candidate", "release-notes") if approval else ()
        stages.append(stage("release", inputs=("test-results",), dependencies=(stages[-1].id,), outputs=release_outputs))
        mapping = {
            "source-baseline": REVISION, "integrated-revision": REVISION,
            "quality-gate-evidence": files(output), "code-review-diff": files("records/review.diff"),
            **{artifact: files(f"records/{artifact}.json") for artifact in REPORT_STAGES.values()},
            **(bindings or {}),
        }
        if approval:
            stages.append(stage(
                "release-approval", "approval", dependencies=("release", "integration", "quality-gate"),
                inputs=(*release_outputs, "integrated-revision", "quality-gate-evidence"), outputs=("release-decision",),
            ))
            mapping.update({name: files(f"records/{name}") for name in (*release_outputs, "release-decision")})
        run = self.store.create(plan(*stages), artifact_mapping=mapping)
        self.completed(run, "integration")
        return run

    def write_report(self, run, name, **overrides):
        artifact = REPORT_STAGES[name]
        record = self.store.inspect(run.id).stages[name]
        [path] = run.artifact_mapping[artifact]["paths"]
        (self.root / path).write_text(json.dumps({
            "artifact_id": artifact, "stage_id": name, "attempt_id": record.attempt_id,
            "passed": True, "revision": self.baseline, **overrides,
        }))
        return self.adapter.execute.return_value

    def produce_reports(self, run, **last_overrides):
        for name in REPORT_STAGES:
            overrides = last_overrides if name == "security-review" else {}
            self.adapter.execute.side_effect = lambda request: self.write_report(run, name, **overrides)
            self.completed(run, name)
        self.adapter.execute.side_effect = None

    def test_release_review_decision_and_completion_block_checkout_or_quality_drift(self):
        for approved in (False, True):
            for drift, error in (
                ("HEAD", "does not match the checked-out revision"),
                ("dirty", "requires a clean Git checkout"),
                ("report", "Gate 'quality-gate' is stale"),
                ("quality", "Gate 'quality-gate' is stale"),
            ):
                with self.subTest(approved=approved, drift=drift):
                    self.new_project()
                    run = self.create_quality_run(approval=True)
                    self.produce_reports(run)
                    self.completed(run, "quality-gate")
                    self.adapter.execute.side_effect = self.write_outputs
                    self.completed(run, "release")
                    gate = "release-approval"
                    review = inspect_approval(self.store, run.id, gate)
                    if approved:
                        decide_approval(self.store, run.id, gate, approved=True, review_id=review.review_id)
                        self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.RUN_COMPLETE)
                    self.adapter.execute.reset_mock()
                    if drift == "HEAD":
                        self.git("commit", "--allow-empty", "-qm", "Unreviewed clean commit")
                    elif drift == "dirty":
                        (self.root / "untracked").touch()
                    else:
                        filename = "security-review-result.json" if drift == "report" else "quality.json"
                        path = self.root / "records" / filename
                        original = path.read_bytes()
                        path.write_bytes(b"Revised quality evidence")
                    saved = self.store.inspect(run.id)
                    with self.assertRaisesRegex(ArtifactError, error):
                        inspect_approval(self.store, run.id, gate)
                    self.assertEqual(self.store.inspect(run.id), saved)
                    if approved:
                        result = self.runner.advance(run.id)
                        self.assertIs(result.status, AdvanceStatus.BLOCKED)
                        self.assertIn(error, result.diagnostics)
                        evidence = self.store.inspect(run.id).stages[gate].evidence
                        self.assertEqual("approval_invalidation" in evidence, drift in ("report", "quality"))
                    else:
                        with self.assertRaisesRegex(ArtifactError, error):
                            decide_approval(self.store, run.id, gate, approved=True, review_id=review.review_id)
                        self.assertIs(self.store.inspect(run.id).stages[gate].status, StageStatus.PENDING)
                        self.assertFalse((self.root / "records/release-decision").exists())
                    self.adapter.execute.assert_not_called()
                    if drift == "HEAD":
                        self.git("checkout", "-q", "--detach", self.baseline)
                    elif drift == "dirty":
                        (self.root / "untracked").unlink()
                    else:
                        path.write_bytes(original)
                        self.assertIn("Gate 'quality-gate' is stale", self.runner.advance(run.id).diagnostics)
                        continue
                    if not approved:
                        decide_approval(self.store, run.id, gate, approved=True, review_id=review.review_id)
                    self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.RUN_COMPLETE)

    def test_report_aliases_are_rejected_before_dispatch(self):
        for alias in ("path", "symlink", "hard-link"):
            with self.subTest(alias=alias):
                self.new_project()
                qa = "records/test-results.json"
                review = "records/code-review-result.json"
                if alias == "symlink":
                    (self.root / review).symlink_to(Path(qa).name)
                elif alias == "hard-link":
                    (self.root / qa).write_text("Original")
                    os.link(self.root / qa, self.root / review)
                run = self.create_quality_run(bindings={"code-review-result": files(qa if alias == "path" else review)})
                blocked = self.runner.advance(run.id)
                self.assertIs(blocked.status, AdvanceStatus.BLOCKED)
                self.assertIn("share a file", blocked.diagnostics)
                self.adapter.execute.assert_not_called()

    def test_report_alias_is_rechecked_when_quality_consumes_evidence(self):
        self.new_project()
        run = self.create_quality_run()
        self.produce_reports(run)
        report = self.root / "records/code-review-result.json"
        report.unlink()
        os.link(self.root / "records/test-results.json", report)
        blocked = self.runner.advance(run.id)
        self.assertIs(blocked.status, AdvanceStatus.BLOCKED)
        self.assertIn("share a file", blocked.diagnostics)
        self.assertFalse((self.root / "records/quality.json").exists())

    def test_mismatched_report_identity_is_rejected(self):
        for overrides in (
            {"stage_id": "code-review"}, {"attempt_id": "different"}, {"artifact_id": "code-review-result"},
            {"revision": "a" * 40}, {"passed": "true"},
        ):
            with self.subTest(overrides=overrides):
                self.new_project()
                run = self.create_quality_run()
                self.adapter.execute.side_effect = lambda request: self.write_report(run, "testing", **overrides)
                blocked = self.runner.advance(run.id)
                self.assertIs(blocked.status, AdvanceStatus.BLOCKED)
                self.assertIs(self.store.inspect(run.id).stages["testing"].status, StageStatus.FAILED)

    def test_distinct_reports_pass_for_one_commit_and_a_negative_report_fails_quality(self):
        for passed in (True, False):
            with self.subTest(passed=passed):
                self.new_project()
                run = self.create_quality_run()
                self.produce_reports(run, passed=passed)
                result = self.runner.advance(run.id)
                path = self.root / "records/quality.json"
                self.assertIs(result.status, AdvanceStatus.COMPLETED if passed else AdvanceStatus.FAILED)
                if passed:
                    self.assertEqual(json.loads(path.read_bytes())["revision"], self.baseline)
                else:
                    self.assertFalse(path.exists())

    def test_changed_or_removed_reports_persistently_block_release(self):
        for artifact in REPORT_STAGES.values():
            for removed in (True, False):
                with self.subTest(artifact=artifact, removed=removed):
                    self.new_project()
                    run = self.create_quality_run()
                    self.produce_reports(run)
                    self.completed(run, "quality-gate")
                    original = self.store.inspect(run.id).stages["quality-gate"]
                    report = self.root / f"records/{artifact}.json"
                    content = report.read_bytes()
                    if removed:
                        report.unlink()
                    else:
                        report.write_bytes(content + b" ")
                    result = self.runner.advance(run.id)
                    self.assertEqual(result.stage_id, "release")
                    self.assertIs(result.status, AdvanceStatus.BLOCKED)
                    self.assertIn("Gate 'quality-gate' is stale", result.diagnostics)
                    self.assertIn(artifact, result.diagnostics)
                    report.write_bytes(content)
                    store = RunStore(self.root)
                    reopened = SequentialOrchestrator(store, self.adapter, checks=SDLC_CHECKS)
                    self.assertIs(reopened.advance(run.id).status, AdvanceStatus.BLOCKED)
                    saved = store.inspect(run.id).stages["quality-gate"]
                    self.assertEqual(saved.attempt_id, original.attempt_id)
                    self.assertEqual(saved.evidence["gate_pass"], original.evidence["gate_pass"])
                    self.assertIn("gate_invalidation", saved.evidence)
                    self.assertEqual(self.adapter.execute.call_count, len(REPORT_STAGES))

    def test_changed_gate_output_blocks_indirect_dependents_and_run_completion(self):
        for finished in (False, True):
            with self.subTest(finished=finished):
                self.new_project()
                run = self.create_quality_run(indirect=True)
                self.produce_reports(run)
                self.completed(run, "quality-gate")
                self.completed(run, "prepare-release")
                if finished:
                    self.completed(run, "release")
                (self.root / "records/quality.json").write_text("Different evidence")
                result = self.runner.advance(run.id)
                self.assertIs(result.status, AdvanceStatus.BLOCKED)
                self.assertEqual(result.stage_id, None if finished else "release")
                self.assertIn("Output evidence differs", result.diagnostics)

    def test_gate_pass_without_starting_evidence_cannot_authorize_work(self):
        self.new_project()
        run = self.create_candidate_run()
        self.completed(run, "integration")
        legacy = self.store.inspect(run.id).stages["integration"].evidence
        del legacy["starting_outputs"]
        with closing(sqlite3.connect(self.store.database_path)) as db, db:
            db.execute("UPDATE stages SET evidence = ? WHERE run_id = ? AND stage_id = 'integration'",
                       (json.dumps(legacy), run.id))
        result = self.runner.advance(run.id)
        self.assertIs(result.status, AdvanceStatus.BLOCKED)
        self.assertIn("no recorded starting output evidence", result.diagnostics)
        self.assertEqual(self.store.inspect(run.id).stages["integration"].evidence["gate_pass"], legacy["gate_pass"])
        self.adapter.execute.assert_called_once()

    def test_legacy_agent_output_provenance_is_required_for_approval_and_progression(self):
        for change in ("missing", "missing-artifact", "unchanged", "wrong-path", "valid-reuse", "changed-original"):
            with self.subTest(change=change):
                self.new_project()
                output = self.root / "records" / "draft"
                output.write_text("Original")
                reuse = change in ("valid-reuse", "changed-original")
                mapping = {"draft": {**files("records/draft"), "reuse_original": reuse}}
                run = self.store.create(plan(
                    stage("author", outputs=("draft",)),
                    stage("approve", "approval", inputs=("draft",), dependencies=("author",)),
                    stage("next", dependencies=("approve",)),
                ), artifact_mapping=mapping)
                if not reuse:
                    self.adapter.execute.side_effect = self.write_outputs
                self.completed(run, "author")
                self.adapter.execute.reset_mock()
                evidence = self.store.inspect(run.id).stages["author"].evidence
                if change == "missing":
                    del evidence["starting_outputs"]
                elif change == "missing-artifact":
                    evidence["starting_outputs"] = {}
                elif change == "unchanged":
                    evidence["starting_outputs"]["draft"] = evidence["artifacts"]["draft"]["files"]
                elif change == "wrong-path":
                    evidence["starting_outputs"]["draft"] = {"records/other": None}
                elif change == "changed-original":
                    evidence["starting_outputs"]["draft"]["records/draft"] = "0" * 64
                with closing(sqlite3.connect(self.store.database_path)) as db, db:
                    db.execute("UPDATE stages SET evidence = ? WHERE run_id = ? AND stage_id = 'author'",
                               (json.dumps(evidence), run.id))
                store = RunStore(self.root)
                self.assertEqual(store.inspect(run.id).stages["author"].evidence, evidence)
                runner = SequentialOrchestrator(store, self.adapter)
                result = runner.advance(run.id)
                self.adapter.execute.assert_not_called()
                if change == "valid-reuse":
                    self.assertIs(result.status, AdvanceStatus.WAITING_APPROVAL)
                    decide_approval(store, run.id, "approve", approved=True, review_id=result.approval.review_id)
                    self.assertIs(runner.advance(run.id).status, AdvanceStatus.COMPLETED)
                    self.assertIs(runner.advance(run.id).status, AdvanceStatus.RUN_COMPLETE)
                else:
                    self.assertIs(result.status, AdvanceStatus.BLOCKED)
                    self.assertIn("production evidence", result.diagnostics)
                    with self.assertRaisesRegex(ArtifactError, "production evidence"):
                        inspect_approval(store, run.id, "approve")
                    self.assertIs(store.inspect(run.id).stages["next"].status, StageStatus.PENDING)

    def test_legacy_agent_without_starting_evidence_blocks_completion(self):
        self.new_project()
        run = self.store.create(plan(stage("author", outputs=("draft",))),
                                artifact_mapping={"draft": files("records/draft")})
        self.adapter.execute.side_effect = self.write_outputs
        self.completed(run, "author")
        self.adapter.execute.reset_mock()
        evidence = self.store.inspect(run.id).stages["author"].evidence
        del evidence["starting_outputs"]
        with closing(sqlite3.connect(self.store.database_path)) as db, db:
            db.execute("UPDATE stages SET evidence = ? WHERE run_id = ?", (json.dumps(evidence), run.id))
        self.assertIs(self.store.inspect(run.id).stages["author"].status, StageStatus.SUCCEEDED)
        result = self.runner.advance(run.id)
        self.assertIs(result.status, AdvanceStatus.BLOCKED)
        self.assertIn("starting output evidence", result.diagnostics)
        self.adapter.execute.assert_not_called()

    def test_untouched_preexisting_report_fails_completion_and_recovery(self):
        for interrupted in (False, True):
            with self.subTest(interrupted=interrupted):
                self.new_project()
                run = self.create_quality_run()
                artifact = "test-results"
                path = self.root / f"records/{artifact}.json"
                path.write_text("Old report")
                if interrupted:
                    self.adapter.execute.side_effect = KeyboardInterrupt
                    with self.assertRaises(KeyboardInterrupt):
                        self.runner.advance(run.id)
                    record = self.store.inspect(run.id).stages["testing"]
                    evidence = {artifact: asdict(capture_files(self.root, artifact, (path,)))}
                    with self.assertRaisesRegex(RunStateError, "was not produced by this attempt"):
                        self.store.resolve_interrupted(
                            run.id, "testing", attempt_id=record.attempt_id, operator="reviewer",
                            prior_work_stopped=True, evidence={"artifacts": evidence},
                        )
                    other = self.store.create(plan(stage("other")), artifact_mapping={})
                    self.assertIs(self.runner.advance(other.id).status, AdvanceStatus.INTERRUPTED)
                else:
                    blocked = self.runner.advance(run.id)
                    self.assertIn("was not produced by this attempt", blocked.diagnostics)
                    self.assertIs(blocked.status, AdvanceStatus.BLOCKED)
                    self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.BLOCKED)
                self.assertEqual(path.read_text(), "Old report")

    def test_original_reuse_requires_explicit_contract_and_exact_bytes(self):
        for edited in (False, True):
            with self.subTest(edited=edited):
                self.new_project()
                path = self.root / "records/original.md"
                path.write_text("Original document")
                run = self.store.create(
                    plan(stage("document", outputs=("original",))),
                    artifact_mapping={"original": {**files("records/original.md"), "reuse_original": True}},
                )
                if edited:
                    def edit_original(request):
                        path.write_text("Changed document")
                        return self.adapter.execute.return_value

                    self.adapter.execute.side_effect = edit_original
                    blocked = self.runner.advance(run.id)
                    self.assertIs(blocked.status, AdvanceStatus.BLOCKED)
                    self.assertIn("changed after the attempt started", blocked.diagnostics)
                else:
                    self.completed(run, "document")
                    message = json.loads(self.adapter.execute.call_args.args[0].prompt.split("\n\n", 1)[1])
                    self.assertEqual(message["reused_original_outputs"], {"original": ["records/original.md"]})
                    self.assertEqual(message["expected_file_outputs"], {})
                    evidence = self.store.inspect(run.id).stages["document"].evidence
                    self.assertEqual(evidence["starting_outputs"]["original"], evidence["artifacts"]["original"]["files"])

    def test_recovery_accepts_new_report_for_the_original_attempt(self):
        self.new_project()
        run = self.create_quality_run()

        def interrupt(request):
            self.write_report(run, "testing")
            raise KeyboardInterrupt

        self.adapter.execute.side_effect = interrupt
        with self.assertRaises(KeyboardInterrupt):
            self.runner.advance(run.id)
        record = self.store.inspect(run.id).stages["testing"]
        path = self.root / "records/test-results.json"
        report = asdict(capture_files(self.root, "test-results", (path,)))
        saved = self.store.resolve_interrupted(
            run.id, "testing", attempt_id=record.attempt_id, operator="reviewer", prior_work_stopped=True,
            evidence={"artifacts": {"test-results": report}},
        )
        self.assertIs(saved.stages["testing"].status, StageStatus.SUCCEEDED)
        self.assertEqual(saved.stages["testing"].attempt_id, record.attempt_id)
        self.adapter.execute.assert_called_once()

    def test_quality_publication_preserves_input_and_unrelated_file(self):
        for conflict in ("input", "existing"):
            with self.subTest(conflict=conflict):
                self.new_project()
                output = "records/test-results.json" if conflict == "input" else "records/existing"
                if conflict == "existing":
                    (self.root / output).write_bytes(b"Unrelated content")
                run = self.create_quality_run(output=output)
                self.produce_reports(run)
                original = (self.root / output).read_bytes()
                failure = self.runner.advance(run.id)
                expected = "share a file" if conflict == "input" else "already contains different content"
                self.assertIn(expected, failure.diagnostics)
                self.assertEqual((self.root / output).read_bytes(), original)
                self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.BLOCKED)
                self.assertEqual(self.adapter.execute.call_count, len(REPORT_STAGES))

    def test_interrupted_atomic_publication_exposes_no_final_file(self):
        self.new_project()
        run = self.create_quality_run()
        self.produce_reports(run)

        def interrupt(source, destination):
            self.assertTrue(json.loads(source.read_bytes())["passed"])
            self.assertFalse(destination.exists())
            raise KeyboardInterrupt

        with patch("harness.artifacts.os.link", side_effect=interrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.runner.advance(run.id)
        self.assertFalse((self.root / "records/quality.json").exists())
        self.assertEqual(list((self.root / "records").glob(".harness-*")), [])
        self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.INTERRUPTED)
        self.assertEqual(self.adapter.execute.call_count, len(REPORT_STAGES))

    def test_quality_pass_requires_the_bytes_published_by_the_handler(self):
        self.new_project()
        run = self.create_quality_run()
        self.produce_reports(run)

        def replace_content(path, content):
            publish_file(path, content)
            path.write_bytes(b"Different bytes")

        with patch("harness.checks.publish_file", side_effect=replace_content):
            blocked = self.runner.advance(run.id)
        self.assertIn("differs from the trusted result", blocked.diagnostics)
        gate = self.store.inspect(run.id).stages["quality-gate"]
        self.assertIs(gate.status, StageStatus.FAILED)
        self.assertNotIn("gate_pass", gate.evidence)
