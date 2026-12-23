import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing
from dataclasses import asdict, replace
from fnmatch import fnmatchcase
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

from harness.artifacts import capture_files, publish_new_file
from harness.checks import SDLC_CHECKS
from harness.execution import ExecutionResult, ExecutionStatus
from harness.orchestration import AdvanceStatus, SequentialOrchestrator
from harness.run_state import RunExecution, RunStateError, RunStore, StageStatus
from harness.workflow import REVIEW_RESPONSE, REVIEW_STAGES, load_workflow

from .test_orchestration import files, plan, stage


REVIEWERS = tuple(sorted(REVIEW_STAGES))
FINDINGS = "# Findings\n\nChecked the original evidence.\n"
REVISION = {"kind": "revision"}


@unittest.skipUnless(os.name == "posix", "orchestration requires POSIX project locks")
class ReviewerPublicationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.store = RunStore(self.root)
        self.adapter = Mock()
        self.runner = SequentialOrchestrator(self.store, self.adapter, checks=SDLC_CHECKS)
        self.workflow = {item.id: item for item in load_workflow()}
        self.git("init", "-q")
        for path in ("source.py", "test_source.py", "approved.md"):
            (self.root / path).write_text(f"Original {path}\n")
        (self.root / ".gitignore").write_text(".harness/\nrecords/\nreview-diffs/\n")
        self.git("add", ".")
        self.git("commit", "-qm", "Baseline")
        self.baseline = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.run(
            ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
             "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args],
            cwd=self.root, check=True, capture_output=True, text=True, timeout=10,
        ).stdout.strip()

    def review_plan(self, *names, quality=False, bindings=None, producer=True, consumer=True, legacy=False):
        stages = [stage("integration", "deterministic_gate", inputs=("source-baseline",),
                        outputs=("integrated-revision", "code-review-diff") if producer else ("integrated-revision",))]
        mapping = {
            "source-baseline": REVISION, "integrated-revision": REVISION,
            "approved": files("approved.md"), "source": files("source.py"), "unit-tests": files("test_source.py"),
        }
        if producer:
            mapping["code-review-diff"] = files(f"review-diffs/{uuid4().hex}.diff")
        for name in (("testing",) if quality else ()) + names:
            original = self.workflow[name]
            inputs = ("integrated-revision", "approved")
            if name == "code-review" and consumer:
                inputs += ("code-review-diff",)
            # These fixtures can also exercise a reviewer in a standalone orchestration plan.
            stages.append(replace(original, dependencies=("integration",), conditional_dependencies={},
                                  required_artifacts=inputs, output_contract=None if legacy else original.output_contract,
                                  workflow_contract=None))
            for artifact in original.outputs:
                extension = "json" if artifact.endswith("-result") or artifact == "test-results" else "md"
                mapping[artifact] = files(f"records/{artifact}.{extension}")
        if quality:
            reports = ("test-results", *(f"{name}-result" for name in names))
            stages.append(stage("quality-gate", "deterministic_gate", inputs=("integrated-revision", *reports),
                                outputs=("quality-gate-evidence",), dependencies=("testing", *names)))
            mapping["quality-gate-evidence"] = files("records/quality.json")
        stages.append(stage("next", dependencies=(stages[-1].id,)))
        return plan(*stages), {**mapping, **(bindings or {})}

    def create(self, *names, **options):
        review_plan, mapping = self.review_plan(*names, **options)
        run = self.store.create(review_plan, artifact_mapping=mapping)
        result = self.runner.advance(run.id)
        self.assertEqual((result.status, result.stage_id), (AdvanceStatus.COMPLETED, "integration"), result)
        self.adapter.reset_mock(side_effect=True)
        return run

    def output(self, run, name):
        return self.root / run.artifact_mapping[name]["paths"][0]

    def response(self, run, name, request, *, passed=True, alter=json.dumps):
        record = self.store.inspect(run.id).stages[name]
        self.assertEqual(record.status, StageStatus.IN_PROGRESS)
        self.assertEqual(request.role, f"{name}er")
        message = json.loads(request.prompt.split("\n\n", 1)[1])
        expected_inputs = {"integrated-revision": self.baseline, "approved": run.artifact_mapping["approved"]["paths"]}
        if name == "code-review":
            expected_inputs["code-review-diff"] = run.artifact_mapping["code-review-diff"]["paths"]
        self.assertEqual(message["original_inputs"], expected_inputs)
        self.assertEqual(message["stage"], name)
        self.assertEqual(message.keys(), {"stage", "change_references", "original_inputs", "review_response"})
        findings, result = f"{name}-findings", f"{name}-result"
        for artifact in (findings, result):
            self.assertNotIn(run.artifact_mapping[artifact]["paths"][0], request.prompt)
        response = message["review_response"]
        self.assertEqual(response.keys(), {findings, result})
        self.assertEqual(response[result], {
            "artifact_id": result, "stage_id": name, "attempt_id": record.attempt_id,
            "revision": self.baseline, "passed": False,
        })
        response[findings] = FINDINGS
        response[result]["passed"] = passed
        return ExecutionResult(ExecutionStatus.SUCCESS, 0.1, text=alter(response))

    def qa_response(self, run, request):
        self.assertEqual(request.role, "qa-engineer")
        prompt = json.loads(request.prompt.split("\n\n", 1)[1])
        self.assertNotIn("review_response", prompt)
        [report] = prompt["json_reports"]
        self.assertEqual(report["path"], "records/test-results.json")
        self.assertEqual(report["template"]["attempt_id"], self.store.inspect(run.id).stages["testing"].attempt_id)
        for name in ("test-results", "defect-reports"):
            path = self.output(run, name)
            path.parent.mkdir(exist_ok=True)
            path.write_text(json.dumps({**report["template"], "passed": True}) if name == "test-results" else "None")
        return ExecutionResult(ExecutionStatus.SUCCESS, 0.1, text="QA summary")

    def test_all_reviewer_roles_publish_and_quality_uses_their_results_with_qa(self):
        run = self.create(*REVIEWERS, quality=True)
        self.adapter.execute.side_effect = lambda request: self.qa_response(run, request)
        self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.COMPLETED)
        for name in REVIEWERS:
            self.assertEqual(next(item for item in run.plan if item.id == name).output_contract, REVIEW_RESPONSE)
            self.adapter.execute.side_effect = lambda request: self.response(run, name, request)
            outcome = self.runner.advance(run.id)
            self.assertEqual((outcome.status, outcome.stage_id), (AdvanceStatus.COMPLETED, name), outcome)
            record = RunStore(self.root).inspect(run.id).stages[name]
            self.assertEqual(record.evidence["review_publication"], record.evidence["artifacts"])
            findings, result = f"{name}-findings", f"{name}-result"
            self.assertEqual(self.output(run, findings).read_text(), FINDINGS)
            self.assertEqual(json.loads(self.output(run, result).read_text()), {
                "artifact_id": result, "stage_id": name, "attempt_id": outcome.attempt_id,
                "revision": self.baseline, "passed": True,
            })
        gate = self.runner.advance(run.id)
        self.assertEqual((gate.status, gate.stage_id), (AdvanceStatus.COMPLETED, "quality-gate"), gate)
        self.assertEqual(self.adapter.execute.call_count, 4)

    def test_malformed_or_foreign_responses_publish_neither_file_for_each_role(self):
        for name in REVIEWERS:
            findings, result = f"{name}-findings", f"{name}-result"
            malformed = {
                "syntax": lambda _: "{",
                "fenced": lambda data: f"```json\n{json.dumps(data)}\n```",
                "array": lambda data: json.dumps([data]),
                "duplicate artifact": lambda data: json.dumps(data)[:-1] + f', "{findings}": "again"}}',
                "duplicate field": lambda data: json.dumps(data)[:-2] + ', "passed": true}}',
                "missing artifact": lambda data: json.dumps({result: data[result]}),
                "foreign artifact": lambda data: json.dumps({**data, "test-results": data[result]}),
                "blank findings": lambda data: json.dumps({**data, findings: " \n"}),
                "bad unicode": lambda data: json.dumps({**data, findings: "\ud800"}),
                "findings object": lambda data: json.dumps({**data, findings: {"path": "source.py"}}),
                "result string": lambda data: json.dumps({**data, result: json.dumps(data[result])}),
                "missing field": lambda data: json.dumps({**data, result: {"passed": True}}),
            }
            for key, value in {"artifact_id": "test-results", "stage_id": "testing", "attempt_id": "past",
                               "revision": "0" * 40, "passed": 1, "path": "../source.py"}.items():
                malformed[key] = lambda data, key=key, value=value: json.dumps({
                    **data, result: {**data[result], key: value},
                })
            for problem, alter in malformed.items():
                with self.subTest(role=name, problem=problem):
                    run = self.create(name)
                    self.adapter.execute.side_effect = lambda request: self.response(run, name, request, alter=alter)
                    self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.FAILED)
                    saved = self.store.inspect(run.id)
                    self.assertIn("completion_error", saved.stages[name].evidence)
                    self.assertIs(saved.stages["next"].status, StageStatus.PENDING)
                    self.assertFalse(self.output(run, findings).exists())
                    self.assertFalse(self.output(run, result).exists())
                    self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.BLOCKED)
                    self.adapter.execute.assert_called_once()

    def test_protected_or_aliased_mappings_are_rejected_before_dispatch_for_each_role(self):
        records = self.root / "records"
        records.mkdir()
        (records / "occupied.md").write_text(FINDINGS)
        (records / "approved-link").symlink_to(self.root / "approved.md")
        (records / "dangling").symlink_to(records / "missing")
        (records / "nested-link").symlink_to(records, target_is_directory=True)
        (records / "outside-link").symlink_to(self.root.parent, target_is_directory=True)
        os.link(self.root / "test_source.py", records / "test-link")
        foreign = "records/other-review.json"
        for name in REVIEWERS:
            findings, result = f"{name}-findings", f"{name}-result"
            cases = {
                "source": files("source.py"), "tests": files("test_source.py"), "approved": files("approved.md"),
                "traversal": files("records/../source.py"), "absolute": files(str(records / "new.md")),
                "symlink": files("records/approved-link"), "dangling": files("records/dangling"),
                "symlink parent": files("records/nested-link/new.md"), "outside": files("records/outside-link/new.md"),
                "hardlink": files("records/test-link"), "alias": files("records//aliased.md"),
                "dot alias": files("records/./aliased.md"), "reserved": files(".harness/new.md"),
                "same file": files(f"records/{result}.json"), "nested collision": files(f"records/{result}.json/new.md"),
                "case alias": files(f"records/{result.upper()}.JSON"),
                "foreign output": files(foreign), "foreign parent": files(f"{foreign}/new.md"),
                "preexisting": files("records/occupied.md"), "unignored": files("new.md"),
                "multiple files": files("records/a.md", "records/b.md"),
                "reused original": {**files("records/new.md"), "reuse_original": True},
            }
            for problem, binding in cases.items():
                with self.subTest(role=name, problem=problem):
                    run = self.create(name)
                    # Integration also checks artifact mappings. Set the unsafe binding
                    # after integration to exercise the reviewer boundary directly.
                    mapping = {**run.artifact_mapping, findings: binding, "another-review-result": files(foreign)}
                    with closing(sqlite3.connect(self.store.database_path)) as db, db:
                        db.execute("UPDATE runs SET artifact_mapping = ? WHERE id = ?", (json.dumps(mapping), run.id))
                    blocked = self.runner.advance(run.id)
                    self.assertIs(blocked.status, AdvanceStatus.BLOCKED, blocked)
                    self.assertIsNone(blocked.attempt_id)
                    self.adapter.execute.assert_not_called()
                    self.assertFalse(self.output(run, result).exists())
                    self.assertFalse((self.root / foreign).exists())
        self.assertEqual((records / "occupied.md").read_text(), FINDINGS)
        for path in ("source.py", "test_source.py", "approved.md"):
            self.assertEqual((self.root / path).read_text(), f"Original {path}\n")

    def test_each_reviewer_can_report_failure_and_block_the_quality_gate(self):
        for failed in REVIEWERS:
            with self.subTest(role=failed):
                root = f"records/{failed}"
                bindings = {artifact: files(f"{root}/{artifact}.out") for name in (*REVIEWERS, "testing")
                            for artifact in self.workflow[name].outputs}
                bindings["test-results"] = files("records/test-results.json")
                run = self.create(*REVIEWERS, quality=True, bindings=bindings)
                self.adapter.execute.side_effect = lambda request: self.qa_response(run, request)
                self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.COMPLETED)
                for name in REVIEWERS:
                    self.adapter.execute.side_effect = lambda request: self.response(run, name, request, passed=name != failed)
                    self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.COMPLETED)
                gate = self.runner.advance(run.id)
                self.assertIs(gate.status, AdvanceStatus.FAILED, gate)
                self.assertIn(failed, gate.diagnostics)
                self.assertFalse(self.output(run, "quality-gate-evidence").exists())
                self.assertIs(self.store.inspect(run.id).stages["next"].status, StageStatus.PENDING)

    def test_partial_publication_blocks_completion_and_cannot_replay(self):
        for name in REVIEWERS:
            with self.subTest(role=name):
                run = self.create(name)
                self.adapter.execute.side_effect = lambda request: self.response(run, name, request)

                link = os.link

                def fail_result(source, destination, **kwargs):
                    if destination.endswith(".json"):
                        raise OSError("Injected result publication failure")
                    return link(source, destination, **kwargs)

                with patch("harness.artifacts.os.link", side_effect=fail_result):
                    self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.FAILED)
                saved = self.store.inspect(run.id)
                self.assertIs(saved.stages[name].status, StageStatus.FAILED)
                self.assertNotIn("review_publication", saved.stages[name].evidence)
                self.assertNotIn("artifacts", saved.stages[name].evidence)
                self.assertEqual(self.output(run, f"{name}-findings").read_text(), FINDINGS)
                self.assertFalse(self.output(run, f"{name}-result").exists())
                self.assertIs(saved.stages["next"].status, StageStatus.PENDING)
                self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.BLOCKED)
                self.adapter.execute.assert_called_once()

    def test_existing_file_created_during_adapter_execution_blocks_both_publications(self):
        name = "code-review"
        run = self.create(name)
        result_path = self.output(run, f"{name}-result")

        def occupied(request):
            result_path.parent.mkdir()
            result_path.write_text("Already owned")
            return self.response(run, name, request)

        self.adapter.execute.side_effect = occupied
        self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.FAILED)
        self.assertEqual(result_path.read_text(), "Already owned")
        self.assertFalse(self.output(run, f"{name}-findings").exists())

    def test_input_or_checkout_drift_during_review_blocks_publication(self):
        (self.root / "records").mkdir()
        original = self.root / "records/original.md"
        original.write_text("Approved evidence")
        for drift in ("input", "checkout"):
            with self.subTest(drift=drift):
                name = "code-review"
                run = self.create(name, bindings={"approved": files("records/original.md")})

                def change(request):
                    if drift == "input":
                        original.write_text("Changed evidence")
                    else:
                        self.git("commit", "--allow-empty", "-qm", "Checkout drift")
                    return self.response(run, name, request)

                self.adapter.execute.side_effect = change
                self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.FAILED)
                self.assertFalse(self.output(run, f"{name}-findings").exists())
                self.assertFalse(self.output(run, f"{name}-result").exists())

    def test_changed_published_bytes_do_not_establish_review_evidence(self):
        name = "design-review"
        run = self.create(name)
        self.adapter.execute.side_effect = lambda request: self.response(run, name, request)

        def substitute(root, path, content):
            publish_new_file(root, path, content)
            if path.suffix == ".json":
                self.output(run, f"{name}-findings").write_text("Substituted findings")

        with patch("harness.reviewer.publish_new_file", side_effect=substitute):
            self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.FAILED)
        evidence = self.store.inspect(run.id).stages[name].evidence
        self.assertNotIn("review_publication", evidence)
        self.assertNotIn("artifacts", evidence)

    def test_publication_never_follows_a_parent_link_replaced_after_validation(self):
        name = "design-review"
        run = self.create(name)
        records = self.root / "records"
        outside = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.adapter.execute.side_effect = lambda request: self.response(run, name, request)

        def swap_parent(root, path, content):
            records.symlink_to(outside, target_is_directory=True)
            publish_new_file(root, path, content)

        with patch("harness.reviewer.publish_new_file", side_effect=swap_parent):
            self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.FAILED)
        self.assertEqual(list(outside.iterdir()), [])

    def test_git_ignored_tracked_path_is_rejected_even_when_absent_from_the_worktree(self):
        name = "security-review"
        path = self.root / "records/source.py"
        path.parent.mkdir()
        path.write_text("Tracked source\n")
        self.git("add", "-f", "records/source.py")
        self.git("commit", "-qm", "Track ignored source")
        self.git("update-index", "--skip-worktree", "records/source.py")
        path.unlink()
        run = self.create(name, bindings={f"{name}-findings": files("records/source.py")})
        blocked = self.runner.advance(run.id)
        self.assertIs(blocked.status, AdvanceStatus.BLOCKED, blocked)
        self.assertIn("untracked, Git-ignored", blocked.diagnostics)
        self.adapter.execute.assert_not_called()
        self.assertFalse(path.exists())

    def test_interrupted_publication_recovers_only_a_complete_verified_checkpoint(self):
        for name in REVIEWERS:
            for checkpoint in (False, True):
                with self.subTest(role=name, checkpoint=checkpoint):
                    folder = f"records/{name}/{checkpoint}"
                    run = self.create(name, bindings={artifact: files(f"{folder}/{artifact}")
                                                      for artifact in self.workflow[name].outputs})
                    self.adapter.execute.side_effect = lambda request: self.response(run, name, request)
                    findings, result = f"{name}-findings", f"{name}-result"

                    def interrupt(root, path, content):
                        if path.name == result:
                            raise RuntimeError("Process interrupted during publication")
                        publish_new_file(root, path, content)

                    failure = (patch.object(RunExecution, "finish", side_effect=RunStateError("Commit interrupted"))
                               if checkpoint else patch("harness.reviewer.publish_new_file", side_effect=interrupt))
                    with failure:
                        outcome = self.runner.advance(run.id)
                    self.assertIs(outcome.status, AdvanceStatus.INTERRUPTED, outcome)
                    self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.INTERRUPTED)
                    store = RunStore(self.root)
                    saved = store.inspect(run.id).stages[name].evidence
                    self.assertEqual("review_publication" in saved, checkpoint)

                    def recover(artifacts):
                        return store.resolve_interrupted(run.id, name, attempt_id=outcome.attempt_id,
                                                         operator="fixture", prior_work_stopped=True,
                                                         evidence={"artifacts": artifacts})

                    def capture():
                        return {artifact: asdict(capture_files(self.root, artifact, (self.output(run, artifact),)))
                                for artifact in (findings, result)}

                    if checkpoint:
                        path = self.output(run, findings)
                        path.write_text("Substituted findings")
                        with self.assertRaises(RunStateError):
                            recover(capture())
                        path.write_text(FINDINGS)
                        self.assertIs(recover(saved["review_publication"]).stages[name].status, StageStatus.SUCCEEDED)
                    else:
                        self.assertFalse(self.output(run, result).exists())
                        self.output(run, result).write_text(json.dumps({
                            "artifact_id": result, "stage_id": name, "attempt_id": outcome.attempt_id,
                            "revision": self.baseline, "passed": True,
                        }))
                        with self.assertRaisesRegex(RunStateError, "recorded Harness review publication"):
                            recover(capture())
                        store.resolve_interrupted(run.id, name, attempt_id=outcome.attempt_id, operator="fixture",
                                                  prior_work_stopped=True, stop_run=True)
                    self.adapter.execute.assert_called_once()

    def test_new_sdlc_plan_rejects_incomplete_diff_handoff(self):
        for producer, consumer in ((False, True), (True, False), (False, False)):
            with self.subTest(producer=producer, consumer=consumer):
                review_plan, mapping = self.review_plan("code-review", producer=producer, consumer=consumer)
                with self.assertRaisesRegex(RunStateError, "code-review-diff"):
                    self.store.create(review_plan, artifact_mapping=mapping)
                self.assertFalse(self.store.database_path.exists())

    def test_inconsistent_reviewer_identity_cannot_disable_sdlc_validation(self):
        for stage_id, role in (("code-reveiw", "code-reviewer"), ("code-review", "security-reviewer")):
            with self.subTest(stage_id=stage_id, role=role):
                review = stage(stage_id)
                malformed = replace(review, role=role)
                with self.assertRaisesRegex(RunStateError, "must use stage code-review with role code-reviewer"):
                    self.store.create(plan(malformed), artifact_mapping={})
                self.assertFalse(self.store.database_path.exists())

    def test_missing_or_skipped_code_review_is_rejected(self):
        ordinary = stage("next")
        review = replace(stage("code-review"), role="code-reviewer")
        for candidate in (
            replace(plan(ordinary), workflow_contract="sdlc"),
            replace(plan(ordinary), skipped=(review,)),
            plan(stage("quality-gate", "deterministic_gate")),
            plan(stage("finish", inputs=("code-review-result",))),
        ):
            with self.subTest(candidate=candidate):
                with self.assertRaisesRegex(RunStateError, "requires an active code-review"):
                    self.store.create(candidate, artifact_mapping={})
                self.assertFalse(self.store.database_path.exists())

    def test_workflow_declarations_cannot_hide_sdlc_intent(self):
        renamed = stage("code-reveiw")
        stage_contract = replace(renamed, workflow_contract="sdlc")
        for candidate, error in (
            (replace(plan(renamed), workflow_contract="sdlc"), "requires an active code-review"),
            (plan(stage_contract), "requires an active code-review"),
            (replace(plan(stage_contract), workflow_contract="generic"), "conflicts"),
            (replace(plan(stage("code-review")), workflow_contract="generic"), "conflicts"),
            (plan(replace(stage("elsewhere"), role="code-reviewer", workflow_contract="generic")), "conflicts"),
            (replace(plan(stage("renamed", outputs=("code-review-result",))), workflow_contract="generic"), "conflicts"),
            (replace(plan(renamed), workflow_contract="unknown"), "Unknown workflow contract"),
        ):
            with self.subTest(candidate=candidate):
                with self.assertRaisesRegex(RunStateError, error):
                    self.store.create(candidate, artifact_mapping={})
                self.assertFalse(self.store.database_path.exists())

    def test_canonical_review_does_not_hide_a_second_reviewer_identity(self):
        review_plan, mapping = self.review_plan("code-review")
        alias = replace(stage("alias"), role="code-reviewer")
        for candidate in (
            replace(review_plan, groups=(*review_plan.groups, (alias,))),
            replace(review_plan, skipped=(alias,)),
        ):
            with self.assertRaisesRegex(RunStateError, "must use stage code-review with role code-reviewer"):
                self.store.create(candidate, artifact_mapping=mapping)
            self.assertFalse(self.store.database_path.exists())

    def test_new_run_cannot_use_revision_only_legacy_plan(self):
        review_plan, mapping = self.review_plan("code-review", producer=False, consumer=False, legacy=True)
        with self.assertRaisesRegex(RunStateError, "code-review-diff"):
            self.store.create(review_plan, artifact_mapping=mapping)
        self.assertFalse(self.store.database_path.exists())

    def test_generic_plan_can_use_revision_only_integration(self):
        run = self.create(producer=False)
        self.assertEqual(run.plan[0].outputs, ("integrated-revision",))
        self.adapter.execute.return_value = ExecutionResult(ExecutionStatus.SUCCESS, 0.1)
        self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.COMPLETED)

    def test_saved_legacy_plan_keeps_direct_file_contract(self):
        name = "code-review"
        # Seed a revision-only snapshot using the creation behavior before Stage 4.
        with patch("harness.run_state._validate_new_sdlc_plan"):
            run = self.create(name, producer=False, consumer=False, legacy=True)
        with closing(sqlite3.connect(self.store.database_path)) as db, db:
            encoded, = db.execute("SELECT plan FROM runs WHERE id = ?", (run.id,)).fetchone()
            old_plan = json.loads(encoded)
            for item in old_plan["stages"]:
                del item["output_contract"]
            db.execute("UPDATE runs SET plan = ? WHERE id = ?", (json.dumps(old_plan), run.id))

        def legacy(request):
            message = json.loads(request.prompt.split("\n\n", 1)[1])
            self.assertNotIn("review_response", message)
            [report] = message["json_reports"]
            path = self.root / report["path"]
            path.parent.mkdir(exist_ok=True)
            path.write_text(json.dumps({**report["template"], "passed": True}))
            self.output(run, f"{name}-findings").write_text(FINDINGS)
            return ExecutionResult(ExecutionStatus.SUCCESS, 0.1, text="Legacy summary")

        self.adapter.execute.side_effect = legacy
        self.assertIs(self.runner.advance(run.id).status, AdvanceStatus.COMPLETED)
        record = self.store.inspect(run.id).stages[name]
        self.assertNotIn("review_publication", record.evidence)


class ReviewerPermissionsTests(unittest.TestCase):
    def test_opencode_1_19_6_effective_reviewer_permissions(self):
        executable = shutil.which("opencode")
        if not executable or os.name != "posix":
            self.skipTest("OpenCode 1.19.6 on POSIX is required for the effective configuration check")
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        project = root / "project"
        project.mkdir()
        repo = Path(__file__).resolve().parents[2]
        shutil.copyfile(repo / "opencode.jsonc", project / "opencode.jsonc")
        shutil.copytree(repo / "harness" / "roles", project / "harness" / "roles")
        env = {key: val for key, val in os.environ.items() if not key.startswith(("OPENCODE_", "XDG_"))}
        env.pop("PWD", None)
        env.update({
            "XDG_CONFIG_HOME": str(root / "config"), "XDG_DATA_HOME": str(root / "data"),
            "XDG_CACHE_HOME": str(root / "cache"), "XDG_STATE_HOME": str(root / "state"),
            "OPENCODE_DISABLE_MODELS_FETCH": "true", "OPENCODE_DISABLE_AUTOUPDATE": "true",
            "OPENCODE_DISABLE_DEFAULT_PLUGINS": "true",
        })

        def opencode(*args):
            return subprocess.run([executable, *args], cwd=project, env=env, check=True,
                                  capture_output=True, text=True, timeout=30).stdout

        if opencode("--version").strip() != "1.19.6":
            self.skipTest("Effective rules are qualified for OpenCode 1.19.6")
        listing = opencode("agent", "list")
        for name in REVIEWERS:
            with self.subTest(role=name):
                match = re.search(rf"^{name}er \(all\)\s*(\[.*?^\])", listing, re.MULTILINE | re.DOTALL)
                self.assertIsNotNone(match)
                rules = json.loads(match[1])
                for tool in ("edit", "bash", "task"):
                    matching = [rule for rule in rules if fnmatchcase(tool, rule["permission"])]
                    denial = {"permission": tool, "action": "deny", "pattern": "*"}
                    self.assertIn(denial, matching)
                    self.assertTrue(all(rule["action"] == "deny" for rule in matching[matching.index(denial):]))
