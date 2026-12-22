import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

from harness.__main__ import main
from harness.artifacts import capture_files
from harness.checks import SDLC_CHECKS
from harness.execution import ExecutionResult, ExecutionStatus
from harness.orchestration import AdvanceStatus, SequentialOrchestrator, decide_approval, inspect_approval
from harness.planning import build_plan
from harness.run_state import ProjectBusyError, RunStateError, RunStore, StageStatus
from harness.tests.test_orchestration import files, plan, stage
from harness.workflow import load_workflow


@unittest.skipUnless(os.name == "posix", "approval requires POSIX project locks")
class ApprovalTests(unittest.TestCase):
    def setUp(self):
        import pwd

        self.operator = pwd.getpwuid(os.geteuid()).pw_name
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = RunStore(self.root)
        self.adapter = Mock()
        self.adapter.execute.return_value = ExecutionResult(ExecutionStatus.SUCCESS, 0.1)
        self.original = self.root / "original.md"
        self.original.write_text("Reviewed original", encoding="utf-8")

    def create(self):
        return self.store.create(plan(
            stage("review-gate", "approval", inputs=("design",), outputs=("decision",)),
            stage("implementation", inputs=("decision",), dependencies=("review-gate",)),
            stage("later", dependencies=("implementation",)),
        ), artifact_mapping={"design": files("original.md"), "decision": files("records/decision.json")})

    def cli(self, *args):
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            status = main(list(args))
        return status, json.loads(stdout.getvalue())

    def test_cli_inspects_and_approves_without_backend_then_reopens(self):
        run = self.create()
        project = ("--project-root", str(self.root))
        with patch("harness.opencode.OpenCodeAdapter", return_value=self.adapter) as factory:
            rv, review = self.cli("run", "inspect", *project, run.id, "--gate", "review-gate")
            self.assertEqual(rv, 0)
            self.assertEqual(list(review["inputs"]["design"]["files"]), ["original.md"])
            self.assertEqual(self.store.inspect(run.id), run)
            rv, decision = self.cli("run", "approve", *project, run.id, "review-gate",
                                    "--review-id", review["review_id"])
            self.assertEqual(rv, 0)
            self.assertEqual(decision["operator"], self.operator)
            self.assertIsNotNone(datetime.fromisoformat(decision["recorded_at"]).tzinfo)
            factory.assert_not_called()
            saved = RunStore(self.root).inspect(run.id)
            self.assertEqual(saved.stages["review-gate"].evidence["approval"], decision)
            self.assertEqual(saved.stages["review-gate"].evidence["inputs"], review["inputs"])
            self.assertIsNone(saved.stages["review-gate"].attempt_id)
            self.assertIs(saved.stages["implementation"].status, StageStatus.PENDING)
            _, advance = self.cli("run", "advance", *project, run.id)
            self.assertEqual(advance["stage_id"], "implementation")
        self.adapter.execute.assert_called_once()
        self.assertIn("records/decision.json", self.adapter.execute.call_args.args[0].prompt)

    def test_pending_and_rejected_approvals_block_without_dispatch(self):
        run = self.create()
        runner = SequentialOrchestrator(self.store, self.adapter)
        waiting = runner.advance(run.id)
        self.assertIs(waiting.status, AdvanceStatus.WAITING_APPROVAL)
        self.assertEqual(waiting.approval, inspect_approval(self.store, run.id, "review-gate"))
        with patch("harness.opencode.OpenCodeAdapter") as factory:
            rv, decision = self.cli("run", "reject", "--project-root", str(self.root), run.id, "review-gate",
                                    "--review-id", waiting.approval.review_id)
            self.assertEqual((rv, decision["decision"]), (0, "reject"))
            factory.assert_not_called()
        record = RunStore(self.root).inspect(run.id).stages["review-gate"]
        self.assertIs(record.status, StageStatus.REJECTED)
        self.assertFalse((self.root / "records/decision.json").exists())
        self.assertIs(runner.advance(run.id).status, AdvanceStatus.BLOCKED)
        self.adapter.execute.assert_not_called()

    def test_changed_evidence_requires_new_review_before_recording_or_dispatch(self):
        run = self.create()
        old = inspect_approval(self.store, run.id, "review-gate")
        self.original.write_text("First edit", encoding="utf-8")
        with self.assertRaisesRegex(RunStateError, "review has changed"):
            decide_approval(self.store, run.id, "review-gate", approved=True, review_id=old.review_id)
        self.assertEqual(self.store.inspect(run.id), run)
        current = inspect_approval(self.store, run.id, "review-gate")
        decide_approval(self.store, run.id, "review-gate", approved=True, review_id=current.review_id)
        self.original.write_text("Second edit", encoding="utf-8")
        runner = SequentialOrchestrator(self.store, self.adapter)
        self.assertIn("Approval 'review-gate' is stale", runner.advance(run.id).diagnostics)
        self.adapter.execute.assert_not_called()
        (self.root / "records/decision.json").rename(self.root / "records/old-decision.json")
        fresh = inspect_approval(self.store, run.id, "review-gate")
        decide_approval(self.store, run.id, "review-gate", approved=True, review_id=fresh.review_id)
        self.assertIs(runner.advance(run.id).status, AdvanceStatus.COMPLETED)
        self.adapter.execute.assert_called_once()

    def test_stale_approval_blocks_transitive_dependent(self):
        run = self.create()
        review = inspect_approval(self.store, run.id, "review-gate")
        decide_approval(self.store, run.id, "review-gate", approved=True, review_id=review.review_id)
        runner = SequentialOrchestrator(self.store, self.adapter)
        self.assertIs(runner.advance(run.id).status, AdvanceStatus.COMPLETED)
        self.original.unlink()
        blocked = runner.advance(run.id)
        self.assertEqual(blocked.stage_id, "later")
        self.assertIn("Approval 'review-gate' is stale", blocked.diagnostics)
        self.adapter.execute.assert_called_once()
        self.original.write_text("Revised after implementation", encoding="utf-8")
        fresh = inspect_approval(self.store, run.id, "review-gate")
        with self.assertRaisesRegex(RunStateError, "affects completed work"):
            decide_approval(self.store, run.id, "review-gate", approved=True, review_id=fresh.review_id)

    def test_decision_cannot_overwrite_an_existing_file(self):
        run = self.create()
        receipt = self.root / "records/decision.json"
        receipt.parent.mkdir()
        receipt.write_text("existing content", encoding="utf-8")
        review = inspect_approval(self.store, run.id, "review-gate")
        with self.assertRaisesRegex(ValueError, "already contains different content"):
            decide_approval(self.store, run.id, "review-gate", approved=True, review_id=review.review_id)
        self.assertEqual(receipt.read_text(encoding="utf-8"), "existing content")
        self.assertEqual(self.store.inspect(run.id), run)

    def test_decision_uses_project_lock_and_inspection_still_works(self):
        run = self.create()
        other = self.create()
        with self.store.execution(other.id):
            review = inspect_approval(self.store, run.id, "review-gate")
            with self.assertRaises(ProjectBusyError):
                decide_approval(self.store, run.id, "review-gate", approved=True, review_id=review.review_id)
        self.assertEqual(self.store.inspect(run.id), run)

    def test_full_sdlc_with_offline_recovery_and_original_handoffs(self):
        def git(*args):
            return subprocess.run(
                ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args],
                cwd=self.root, capture_output=True, text=True, check=True, timeout=10,
            ).stdout.strip()

        git("init", "-q")
        (self.root / ".gitignore").write_text(".harness/\nrecords/\n", encoding="utf-8")
        git("add", ".gitignore", self.original.name)
        git("commit", "-qm", "Initial fixture")
        workflow = load_workflow()
        sequential = build_plan(workflow, "opencode", {"backend", "ui-design", "security-sensitive"})
        stages = [group[0] for group in sequential.groups]
        artifact_names = {"change-request", "design-system", "test-environment", "source-baseline"}
        artifact_names.update(name for item in stages for name in item.outputs)
        bindings = {name: files(f"records/{name}.json") for name in artifact_names}
        for name in ("source-baseline", "integrated-revision"):
            bindings[name] = {"kind": "revision"}
        source_outputs = ("backend-changes", "frontend-changes", "backend-unit-tests", "frontend-unit-tests")
        for name in source_outputs:
            bindings[name] = files(f"{name}.txt")
        (self.root / "records").mkdir()
        for name in ("change-request", "design-system", "test-environment"):
            (self.root / bindings[name]["paths"][0]).write_text(f"Original {name}", encoding="utf-8")
        run = self.store.create(sequential, artifact_mapping=bindings, change_refs=("openspec/changes/example",))
        calls = []
        integrated = None

        def execute(request):
            message = json.loads(request.prompt.split("\n\n", 1)[1])
            name = message["stage"]
            calls.append(name)
            self.assertEqual(request.cwd, self.root)
            if name == "requirements":
                self.assertEqual(message["original_inputs"]["change-request"], ["records/change-request.json"])
            if name == "architecture":
                [original] = message["original_inputs"]["specifications"]
                self.assertEqual((request.cwd / original).read_text(encoding="utf-8"), "Original specifications")
                [approved] = message["original_inputs"]["requirements-decision"]
                self.assertEqual(json.loads((request.cwd / approved).read_text(encoding="utf-8"))["decision"], "approve")
            if "integrated-revision" in message["original_inputs"]:
                self.assertEqual(message["original_inputs"]["integrated-revision"], integrated)
            for artifact, paths in message["expected_file_outputs"].items():
                [path] = paths
                value = f"Original {artifact}"
                if artifact == "test-results" or artifact.endswith("-review-result"):
                    attempt = self.store.inspect(run.id).stages[name].attempt_id
                    value = json.dumps({
                        "passed": True, "revision": integrated, "artifact_id": artifact,
                        "stage_id": name, "attempt_id": attempt,
                    })
                (request.cwd / path).write_text(value, encoding="utf-8")
            if name == "requirements":
                raise KeyboardInterrupt
            return ExecutionResult(ExecutionStatus.SUCCESS, 0.1, text="Summary from the fake worker")

        self.adapter.execute.side_effect = execute
        runner = SequentialOrchestrator(self.store, self.adapter, checks=SDLC_CHECKS)
        with self.assertRaises(KeyboardInterrupt):
            runner.advance(run.id)

        store = RunStore(self.root)
        runner = SequentialOrchestrator(store, self.adapter, checks=SDLC_CHECKS)
        self.assertIs(runner.advance(run.id).status, AdvanceStatus.INTERRUPTED)
        attempt = store.inspect(run.id).stages["requirements"]
        recovered = {}
        for name in stages[0].outputs:
            [path] = bindings[name]["paths"]
            evidence = capture_files(self.root, name, (self.root / path,))
            recovered[name] = {"kind": evidence.kind, "files": evidence.files, "revision": evidence.revision}
        store.resolve_interrupted(run.id, "requirements", attempt_id=attempt.attempt_id, operator=self.operator,
                                  prior_work_stopped=True, evidence={"artifacts": recovered})
        self.assertEqual(calls, ["requirements"])

        reviewed = []
        for item in stages[1:]:
            with self.subTest(stage=item.id):
                if item.id == "integration":
                    git("add", *(f"{name}.txt" for name in source_outputs))
                    git("commit", "-qm", "Integrated fixture")
                    integrated = git("rev-parse", "HEAD")
                    self.assertEqual(git("status", "--porcelain=v1", "--untracked-files=all"), "")
                before = len(calls)
                result = runner.advance(run.id)
                self.assertEqual(result.stage_id, item.id)
                if item.kind == "approval":
                    self.assertIs(result.status, AdvanceStatus.WAITING_APPROVAL)
                    review = inspect_approval(store, run.id, item.id)
                    self.assertEqual(result.approval, review)
                    decide_approval(store, run.id, item.id, approved=True, review_id=review.review_id)
                    reviewed.append(item.id)
                else:
                    self.assertIs(result.status, AdvanceStatus.COMPLETED, result.diagnostics)
                self.assertEqual(len(calls) - before, int(item.kind == "agent"))

        self.assertEqual(reviewed, [item.id for item in stages if item.kind == "approval"])
        self.assertEqual(calls, [item.id for item in stages if item.kind == "agent"])
        self.assertIs(runner.advance(run.id).status, AdvanceStatus.RUN_COMPLETE)
        saved = store.inspect(run.id).stages
        self.assertTrue(all(record.status is StageStatus.SUCCEEDED for record in saved.values()))
        self.assertEqual(saved["requirements"].attempt_id, attempt.attempt_id)
