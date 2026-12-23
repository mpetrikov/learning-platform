import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from dataclasses import asdict
from types import SimpleNamespace
from unittest.mock import Mock, patch

from harness.__main__ import main
from harness.artifacts import ArtifactError, capture_files
from harness.checks import SDLC_CHECKS
from harness.execution import ExecutionResult, ExecutionStatus
from harness.opencode import OpenCodeAdapter
from harness.orchestration import (
    AdvanceStatus, CheckResult, SequentialOrchestrator, decide_approval, inspect_approval,
)
from harness.planning import Plan
from harness.run_state import RunExecution, RunStateError, RunStore, StageStatus
from harness.workflow import Stage

from .test_opencode import completed, records, text_event


def stage(name, kind="agent", *, inputs=(), outputs=(), dependencies=()):
    return Stage(name, kind, "architect" if kind == "agent" else None, (), dependencies, {}, inputs, outputs, False)


def plan(*stages):
    return Plan(tuple((item,) for item in stages), ())


def files(*paths):
    return {"kind": "files", "paths": list(paths)}


@unittest.skipUnless(os.name == "posix", "orchestration requires POSIX project locks")
class OrchestrationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.temporary / "project"
        self.root.mkdir()
        self.store = RunStore(self.root)
        self.adapter = Mock()
        self.adapter.execute.return_value = ExecutionResult(ExecutionStatus.SUCCESS, 0.1, text="Agent summary")

    def create(self, *stages, mapping=None):
        return self.store.create(plan(*stages), artifact_mapping=mapping or {})

    def test_each_advance_runs_once_and_preserves_original_handoff_after_reopen(self):
        (self.root / "original.txt").write_text("Original request")
        run = self.create(
            stage("first", inputs=("request",), outputs=("draft",)),
            stage("second", inputs=("draft",), dependencies=("first",)),
            mapping={"request": files("original.txt"), "draft": files("draft.txt")},
        )

        def produce(request):
            self.assertIs(self.store.inspect(run.id).stages["first"].status, StageStatus.IN_PROGRESS)
            self.assertEqual(request.cwd, self.root)
            self.assertEqual(request.role, "architect")
            self.assertIn("original.txt", request.prompt)
            (request.cwd / "draft.txt").write_text("Original draft")
            return ExecutionResult(ExecutionStatus.SUCCESS, 0.1, text="A summary")

        self.adapter.execute.side_effect = produce
        first = SequentialOrchestrator(self.store, self.adapter).advance(run.id)
        self.assertIs(first.status, AdvanceStatus.COMPLETED)
        self.adapter.execute.assert_called_once()
        self.assertIs(self.store.inspect(run.id).stages["second"].status, StageStatus.PENDING)
        self.adapter.execute.side_effect = None
        runner = SequentialOrchestrator(RunStore(self.root), self.adapter)
        self.assertEqual(runner.advance(run.id).stage_id, "second")
        self.assertEqual(self.adapter.execute.call_count, 2)
        request = self.adapter.execute.call_args.args[0]
        self.assertIn("draft.txt", request.prompt)
        self.assertNotIn("A summary", request.prompt)
        self.assertIs(runner.advance(run.id).status, AdvanceStatus.RUN_COMPLETE)
        self.assertEqual(self.adapter.execute.call_count, 2)

    def test_failure_and_timeout_block_the_saved_plan_without_retry(self):
        for backend, expected, stored in (
            (ExecutionStatus.EXECUTION_FAILURE, AdvanceStatus.FAILED, StageStatus.FAILED),
            (ExecutionStatus.TIMEOUT, AdvanceStatus.TIMED_OUT, StageStatus.TIMED_OUT),
        ):
            with self.subTest(backend=backend):
                run = self.create(stage("first"), stage("second", dependencies=("first",)))
                self.adapter.reset_mock()
                self.adapter.execute.return_value = ExecutionResult(backend, 1, diagnostics="fixture")
                runner = SequentialOrchestrator(self.store, self.adapter)
                result = runner.advance(run.id)
                self.assertIs(result.status, expected)
                state = self.store.inspect(run.id).stages["first"]
                self.assertIs(state.status, stored)
                self.assertEqual(state.evidence["execution"]["status"], backend.value)
                self.assertIs(runner.advance(run.id).status, AdvanceStatus.BLOCKED)
                self.adapter.execute.assert_called_once()

    def test_successful_adapter_with_missing_outputs_saves_completion_failure(self):
        run = self.create(stage("first", outputs=("draft",)), stage("next", dependencies=("first",)),
                          mapping={"draft": files("draft.md")})
        runner = SequentialOrchestrator(self.store, self.adapter)
        self.assertIs(runner.advance(run.id).status, AdvanceStatus.BLOCKED)
        saved = RunStore(self.root).inspect(run.id).stages["first"]
        self.assertIs(saved.status, StageStatus.FAILED)
        self.assertEqual(saved.evidence["execution"]["status"], "success")
        self.assertIn("draft", saved.evidence["completion_error"])
        self.assertIs(runner.advance(run.id).status, AdvanceStatus.BLOCKED)
        legacy = dict(saved.evidence)
        del legacy["completion_error"]
        with closing(sqlite3.connect(self.store.database_path)) as db, db:
            db.execute("UPDATE stages SET evidence = ? WHERE run_id = ? AND stage_id = 'first'",
                       (json.dumps(legacy), run.id))
        self.assertEqual(self.store.inspect(run.id).stages["first"].evidence, legacy)
        self.assertIs(runner.advance(run.id).status, AdvanceStatus.BLOCKED)
        self.adapter.execute.assert_called_once()

    def test_malformed_backend_result_keeps_attempt_unresolved_without_retry(self):
        for result in (
            ExecutionResult("success", 1), ExecutionResult(ExecutionStatus.SUCCESS, True),
            ExecutionResult(ExecutionStatus.SUCCESS, 1, diagnostics=42),
            SimpleNamespace(status=ExecutionStatus.SUCCESS, duration_seconds=1),
        ):
            with self.subTest(result=result):
                run = self.create(stage("first"), stage("next", dependencies=("first",)))
                self.adapter.reset_mock()
                self.adapter.execute.return_value = result
                runner = SequentialOrchestrator(self.store, self.adapter)
                self.assertIs(runner.advance(run.id).status, AdvanceStatus.INTERRUPTED)
                saved = self.store.inspect(run.id).stages["first"]
                self.assertIs(saved.status, StageStatus.IN_PROGRESS)
                self.assertNotIn("execution", saved.evidence)
                self.assertIs(runner.advance(run.id).status, AdvanceStatus.INTERRUPTED)
                self.adapter.execute.assert_called_once()
                self.store.resolve_interrupted(run.id, "first", attempt_id=saved.attempt_id, operator="operator",
                                               prior_work_stopped=True, stop_run=True)

    def test_opencode_timeout_validation_leaves_saved_run_ready_for_explicit_advance(self):
        run = self.create(stage("first"))
        executable = self.root / "opencode"
        executable.touch()
        process = Mock(side_effect=[
            completed(b"architect (all)\n"),
            completed(records(text_event("Agent summary"))),
        ])
        runner = SequentialOrchestrator(self.store, OpenCodeAdapter(runner=process))
        with patch("harness.opencode.shutil.which", return_value=str(executable)) as which:
            rejected = runner.advance(run.id, timeout_seconds=86_401)
            self.assertIs(rejected.status, AdvanceStatus.BLOCKED)
            self.assertIsNone(rejected.attempt_id)
            self.assertIn("86400", rejected.diagnostics)
            self.assertEqual(self.store.inspect(run.id), run)
            which.assert_not_called()
            process.assert_not_called()

            accepted = runner.advance(run.id, timeout_seconds=86_400)
            self.assertIs(accepted.status, AdvanceStatus.COMPLETED, accepted.diagnostics)
            self.assertEqual(self.store.inspect(run.id).stages["first"].attempt_id, accepted.attempt_id)

        self.assertEqual([call.args[0][1:3] for call in process.call_args_list],
                         [["agent", "list"], ["run", "--agent=architect"]])

    def test_adapter_without_timeout_validation_has_no_opencode_limit(self):
        run = self.create(stage("first"))
        result = SequentialOrchestrator(self.store, self.adapter).advance(run.id, timeout_seconds=86_401)
        self.assertIs(result.status, AdvanceStatus.COMPLETED)
        self.adapter.execute.assert_called_once()
        self.assertEqual(self.adapter.execute.call_args.args[0].timeout_seconds, 86_401)

    def test_unknown_attempt_outcome_blocks_other_runs(self):
        first = self.create(stage("first"))
        second = self.create(stage("another"))
        self.adapter.execute.side_effect = RuntimeError("lost connection")
        runner = SequentialOrchestrator(self.store, self.adapter)
        self.assertIs(runner.advance(first.id).status, AdvanceStatus.INTERRUPTED)
        self.assertIs(self.store.inspect(first.id).stages["first"].status, StageStatus.IN_PROGRESS)
        self.assertIs(runner.advance(second.id).status, AdvanceStatus.INTERRUPTED)
        self.adapter.execute.assert_called_once()

    def test_recovery_revalidates_checkpoint_inputs_and_mapped_outputs_without_replay(self):
        request = self.root / "request.md"
        request.write_text("Original", encoding="utf-8")
        output = self.root / "draft.md"
        run = self.create(
            stage("first", inputs=("request",), outputs=("draft",)), stage("next", dependencies=("first",)),
            mapping={"request": files(request.name), "draft": files(output.name)},
        )
        other = self.create(stage("another"))

        def interrupt(_):
            output.write_text("Draft", encoding="utf-8")
            raise RuntimeError("fixture interruption")

        self.adapter.execute.side_effect = interrupt
        result = SequentialOrchestrator(self.store, self.adapter).advance(run.id)
        self.assertIs(result.status, AdvanceStatus.INTERRUPTED)
        store = RunStore(self.root)
        runner = SequentialOrchestrator(store, self.adapter)
        interrupted = store.inspect(run.id).stages["first"]
        self.assertIn("request", interrupted.evidence["inputs"])
        draft = asdict(capture_files(self.root, "draft", (output,)))
        valid = {"artifacts": {"draft": draft}}

        def recover(evidence):
            return store.resolve_interrupted(run.id, "first", attempt_id=interrupted.attempt_id,
                                             operator="operator", prior_work_stopped=True, evidence=evidence)

        def assert_blocked(evidence):
            with self.assertRaises(RunStateError):
                recover(evidence)
            self.assertEqual(store.inspect(run.id).stages["first"], interrupted)
            self.assertIs(runner.advance(run.id).status, AdvanceStatus.INTERRUPTED)
            self.assertIs(runner.advance(other.id).status, AdvanceStatus.INTERRUPTED)
            self.adapter.execute.assert_called_once()

        for bad in ({"comment": "OK"}, {"artifacts": {}}, {"artifacts": {"draft": []}},
                    {"artifacts": {"draft": {**draft, "files": {"elsewhere.md": next(iter(draft["files"].values()))}}}}):
            with self.subTest(evidence=bad):
                assert_blocked(bad)
        request.write_text("Edited", encoding="utf-8")
        assert_blocked(valid)
        request.write_text("Original", encoding="utf-8")
        output.unlink()
        assert_blocked(valid)
        output.write_text("Different draft", encoding="utf-8")
        assert_blocked(valid)
        output.write_text("Draft", encoding="utf-8")
        recovered = recover(valid).stages["first"]
        self.assertIs(recovered.status, StageStatus.SUCCEEDED)
        self.assertEqual(recovered.attempt_id, interrupted.attempt_id)
        self.adapter.execute.assert_called_once()
        self.adapter.execute.side_effect = None
        self.assertEqual(runner.advance(run.id).stage_id, "next")

    def test_recovery_requires_a_saved_trusted_gate_pass_and_rechecks_its_artifacts(self):
        check = stage("gate", "deterministic_gate", outputs=("report",))
        following = stage("next", dependencies=("gate",))
        output = self.root / "report.json"
        first = self.create(check, following, mapping={"report": files(output.name)})
        second = self.create(check, following, mapping={"report": files(output.name)})

        def report(_):
            output.write_text('{"passed": true}', encoding="utf-8")
            return {"artifacts": {"report": asdict(capture_files(self.root, "report", (output,)))}}

        with self.store.execution(first.id) as execution:
            first_id = execution.start("gate")
        with self.assertRaisesRegex(RunStateError, "No trusted passing result"):
            self.store.resolve_interrupted(first.id, "gate", attempt_id=first_id, operator="operator",
                                           prior_work_stopped=True, evidence=report(None))
        self.assertIs(self.store.inspect(first.id).stages["gate"].status, StageStatus.IN_PROGRESS)
        self.store.resolve_interrupted(first.id, "gate", attempt_id=first_id, operator="operator",
                                       prior_work_stopped=True, stop_run=True)

        def trusted_check(context):
            output.write_text(json.dumps({"passed": True, "attempt_id": context.attempt_id}), encoding="utf-8")
            return CheckResult(True)

        handler = Mock(side_effect=trusted_check)
        runner = SequentialOrchestrator(self.store, self.adapter, checks={"gate": handler})
        with patch.object(RunExecution, "finish", side_effect=RunStateError("outcome commit interrupted")):
            result = runner.advance(second.id)
        self.assertIs(result.status, AdvanceStatus.INTERRUPTED)
        store = RunStore(self.root)
        attempt = store.inspect(second.id).stages["gate"]
        self.assertEqual(attempt.evidence["gate_pass"]["version"], 1)
        self.assertEqual(attempt.evidence["gate_pass"]["attempt_id"], attempt.attempt_id)
        valid = {"artifacts": attempt.evidence["gate_pass"]["artifacts"]}
        content = output.read_bytes()
        output.write_text('{"passed": false}', encoding="utf-8")
        with self.assertRaisesRegex(RunStateError, "Output evidence differs"):
            store.resolve_interrupted(second.id, "gate", attempt_id=attempt.attempt_id, operator="operator",
                                      prior_work_stopped=True, evidence=valid)
        self.assertIs(store.inspect(second.id).stages["gate"].status, StageStatus.IN_PROGRESS)
        output.write_bytes(content)
        recovered = store.resolve_interrupted(second.id, "gate", attempt_id=attempt.attempt_id, operator="operator",
                                              prior_work_stopped=True, evidence=valid)
        self.assertIs(recovered.stages["gate"].status, StageStatus.SUCCEEDED)
        self.assertEqual(recovered.stages["gate"].attempt_id, attempt.attempt_id)
        handler.assert_called_once()
        self.adapter.execute.assert_not_called()

    def save_legacy_gate_pass(self, run, *, completed):
        """Restore the gate evidence and status written by revision 1291a1e."""
        with self.store.execution(run.id) as execution:
            attempt_id = execution.start("gate")
        evidence = {"inputs": {}, "starting_outputs": {}, "gate_pass": {
            "attempt_id": attempt_id, "artifacts": {},
        }}
        if completed:
            evidence.update(diagnostics="", artifacts={})
        with closing(sqlite3.connect(self.store.database_path)) as db, db:
            db.execute("UPDATE stages SET status = ?, evidence = ? WHERE run_id = ? AND stage_id = 'gate'",
                       ("succeeded" if completed else "in_progress", json.dumps(evidence), run.id))
        return attempt_id, evidence

    def test_completed_legacy_pass_is_inspectable_but_cannot_authorize_work(self):
        gate = stage("gate", "deterministic_gate")
        agent = stage("next", dependencies=("gate",))
        approval = stage("approval", "approval", outputs=("receipt",), dependencies=("gate",))
        for following in ((), (agent,), (approval,)):
            with self.subTest(following=following):
                run = self.create(gate, *following, mapping={"receipt": files("receipt.json")})
                _, evidence = self.save_legacy_gate_pass(run, completed=True)
                store = RunStore(self.root)
                runner = SequentialOrchestrator(store, self.adapter)
                before = store.inspect(run.id)
                self.assertEqual(before.stages["gate"].evidence, evidence)
                result = runner.advance(run.id)
                self.assertIs(result.status, AdvanceStatus.BLOCKED)
                self.assertIn("unverifiable legacy pass", result.diagnostics)
                if following == (approval,):
                    with self.assertRaisesRegex(ArtifactError, "unverifiable legacy pass"):
                        inspect_approval(store, run.id, "approval")
                    with self.assertRaisesRegex(ArtifactError, "unverifiable legacy pass"):
                        decide_approval(store, run.id, "approval", approved=True, review_id="previous-review-id")
                    self.assertFalse((self.root / "receipt.json").exists())
                self.assertEqual(store.inspect(run.id), before)
        self.adapter.execute.assert_not_called()

    def test_interrupted_legacy_pass_is_inspectable_but_cannot_recover(self):
        run = self.create(stage("gate", "deterministic_gate"), stage("next", dependencies=("gate",)))
        attempt_id, evidence = self.save_legacy_gate_pass(run, completed=False)
        store = RunStore(self.root)
        before = store.inspect(run.id)
        self.assertEqual(before.stages["gate"].evidence, evidence)
        resolution = {"attempt_id": attempt_id, "operator": "operator", "prior_work_stopped": True}
        with self.assertRaisesRegex(RunStateError, "unverifiable legacy pass"):
            store.resolve_interrupted(run.id, "gate", **resolution, evidence={"artifacts": {}})
        self.assertEqual(store.inspect(run.id), before)
        runner = SequentialOrchestrator(store, self.adapter)
        self.assertIs(runner.advance(run.id).status, AdvanceStatus.INTERRUPTED)
        stopped = store.resolve_interrupted(run.id, "gate", **resolution, stop_run=True)
        self.assertIs(stopped.stages["gate"].status, StageStatus.STOPPED)
        self.assertEqual(stopped.stages["gate"].evidence, evidence)
        self.adapter.execute.assert_not_called()

    def test_current_gate_pass_survives_reopen_and_authorizes_completion(self):
        run = self.create(stage("gate", "deterministic_gate"), stage("next", dependencies=("gate",)))
        handler = Mock(return_value=CheckResult(True))
        runner = SequentialOrchestrator(self.store, self.adapter, checks={"gate": handler})
        self.assertIs(runner.advance(run.id).status, AdvanceStatus.COMPLETED)
        store = RunStore(self.root)
        self.assertEqual(store.inspect(run.id).stages["gate"].evidence["gate_pass"]["version"], 1)
        runner = SequentialOrchestrator(store, self.adapter)
        self.assertIs(runner.advance(run.id).status, AdvanceStatus.COMPLETED)
        self.assertIs(runner.advance(run.id).status, AdvanceStatus.RUN_COMPLETE)
        handler.assert_called_once()
        self.adapter.execute.assert_called_once()

    def test_unknown_or_malformed_gate_evidence_version_is_rejected_on_reopen(self):
        run = self.create(stage("gate", "deterministic_gate"))
        _, evidence = self.save_legacy_gate_pass(run, completed=True)
        for version in (True, "1", 1.0, None, 2):
            with self.subTest(version=version):
                evidence["gate_pass"]["version"] = version
                with closing(sqlite3.connect(self.store.database_path)) as db, db:
                    db.execute("UPDATE stages SET evidence = ? WHERE run_id = ?", (json.dumps(evidence), run.id))
                with self.assertRaisesRegex(RunStateError, "Unsupported gate pass evidence format"):
                    RunStore(self.root).inspect(run.id)

    def test_malformed_check_results_cannot_record_a_trusted_pass(self):
        for result in (
            CheckResult("false"), CheckResult(1), CheckResult(True, diagnostics=None),
            CheckResult(True, revisions=[]), CheckResult(True, revisions={"unexpected": "a" * 40}),
            CheckResult(True, published={"unexpected": None}),
            CheckResult(False, revisions={"unexpected": "a" * 40}),
            SimpleNamespace(passed=True, diagnostics="", revisions={}, published={}),
        ):
            with self.subTest(result=result):
                run = self.create(stage("gate", "deterministic_gate"), stage("next", dependencies=("gate",)))
                handler = Mock(return_value=result)
                runner = SequentialOrchestrator(self.store, self.adapter, checks={"gate": handler})
                self.assertIn(runner.advance(run.id).status, (AdvanceStatus.BLOCKED, AdvanceStatus.FAILED))
                saved = self.store.inspect(run.id).stages["gate"]
                self.assertIs(saved.status, StageStatus.FAILED)
                self.assertNotIn("gate_pass", saved.evidence)
                self.assertIs(runner.advance(run.id).status, AdvanceStatus.BLOCKED)
                handler.assert_called_once()
        self.adapter.execute.assert_not_called()

    def test_interrupted_malformed_check_result_cannot_be_recovered_as_a_pass(self):
        run = self.create(stage("gate", "deterministic_gate"), stage("next", dependencies=("gate",)))
        handler = Mock(return_value=CheckResult("false"))
        runner = SequentialOrchestrator(self.store, self.adapter, checks={"gate": handler})
        with patch.object(RunExecution, "finish", side_effect=RunStateError("outcome commit interrupted")):
            self.assertIs(runner.advance(run.id).status, AdvanceStatus.INTERRUPTED)
        saved = self.store.inspect(run.id).stages["gate"]
        self.assertNotIn("gate_pass", saved.evidence)
        with self.assertRaisesRegex(RunStateError, "No trusted passing result"):
            self.store.resolve_interrupted(run.id, "gate", attempt_id=saved.attempt_id, operator="operator",
                                           prior_work_stopped=True, evidence={"artifacts": {}})
        self.assertIs(runner.advance(run.id).status, AdvanceStatus.INTERRUPTED)
        handler.assert_called_once()
        self.adapter.execute.assert_not_called()

    def test_normal_completion_refuses_changed_attempt_inputs(self):
        source = self.root / "input.md"
        source.write_text("Original", encoding="utf-8")
        run = self.create(stage("first", inputs=("source",)), mapping={"source": files(source.name)})

        def change_input(_):
            source.write_text("Edited", encoding="utf-8")
            return ExecutionResult(ExecutionStatus.SUCCESS, .1)

        self.adapter.execute.side_effect = change_input
        result = SequentialOrchestrator(self.store, self.adapter).advance(run.id)
        self.assertIs(result.status, AdvanceStatus.BLOCKED)
        self.assertIn("changed after the attempt started", result.diagnostics)
        self.assertIs(self.store.inspect(run.id).stages["first"].status, StageStatus.FAILED)

    def test_outcome_commit_failure_leaves_attempt_interrupted(self):
        run = self.create(stage("first"))
        with closing(sqlite3.connect(self.store.database_path)) as reader:
            def hold_read_transaction(request):
                reader.execute("BEGIN")
                reader.execute("SELECT status FROM stages").fetchone()
                return ExecutionResult(ExecutionStatus.SUCCESS, 0.1)

            self.adapter.execute.side_effect = hold_read_transaction
            runner = SequentialOrchestrator(self.store, self.adapter)
            result = runner.advance(run.id)

        self.assertIs(result.status, AdvanceStatus.INTERRUPTED)
        self.assertIn("Cannot confirm the saved attempt outcome", result.diagnostics)
        recorded = self.store.inspect(run.id).stages["first"]
        self.assertEqual(recorded.attempt_id, result.attempt_id)
        self.assertIs(recorded.status, StageStatus.IN_PROGRESS)
        self.assertIs(runner.advance(run.id).status, AdvanceStatus.INTERRUPTED)
        self.adapter.execute.assert_called_once()

    def test_approval_waits_without_dispatch_or_state_change(self):
        run = self.create(stage("approval", "approval"), stage("next", dependencies=("approval",)))
        result = SequentialOrchestrator(self.store, self.adapter).advance(run.id)
        self.assertIs(result.status, AdvanceStatus.WAITING_APPROVAL)
        self.assertEqual(self.store.inspect(run.id), run)
        self.adapter.execute.assert_not_called()

    def test_missing_invalid_and_escaping_inputs_block_before_attempt(self):
        (self.temporary / "outside.txt").write_text("outside")
        (self.root / "link").symlink_to(self.temporary / "outside.txt")
        for value in (None, files("missing"), files("../outside.txt"), files("link"), files(".harness/runs.sqlite3")):
            with self.subTest(binding=value):
                run = self.create(stage("first", inputs=("source",)), mapping={"source": value})
                result = SequentialOrchestrator(self.store, self.adapter).advance(run.id)
                self.assertIs(result.status, AdvanceStatus.BLOCKED)
                self.assertIn("source", result.diagnostics)
                self.assertIs(self.store.inspect(run.id).stages["first"].status, StageStatus.PENDING)
        self.adapter.execute.assert_not_called()

    def test_missing_outputs_block_success_and_prevent_next_attempt(self):
        run = self.create(stage("first", outputs=("draft",)), stage("next"), mapping={"draft": files("draft.txt")})
        runner = SequentialOrchestrator(self.store, self.adapter)
        result = runner.advance(run.id)
        self.assertIs(result.status, AdvanceStatus.BLOCKED)
        self.assertIn("draft", result.diagnostics)
        record = self.store.inspect(run.id).stages["first"]
        self.assertIs(record.status, StageStatus.FAILED)
        self.assertEqual(record.evidence["execution"]["text"], "Agent summary")
        self.assertEqual(runner.advance(run.id).stage_id, "first")
        self.adapter.execute.assert_called_once()

    def test_agent_cannot_produce_trusted_revision_evidence(self):
        run = self.create(stage("first", outputs=("revision",)), mapping={"revision": {"kind": "revision"}})
        result = SequentialOrchestrator(self.store, self.adapter).advance(run.id)
        self.assertIs(result.status, AdvanceStatus.BLOCKED)
        self.assertIn("trusted check", result.diagnostics)
        self.assertIs(self.store.inspect(run.id).stages["first"].status, StageStatus.PENDING)
        self.adapter.execute.assert_not_called()

    def test_changed_artifact_evidence_blocks_later_stage(self):
        for is_external in (True, False):
            with self.subTest(external=is_external):
                path = self.root / "source.txt"
                path.write_text("original")
                first = stage("first", inputs=("source",)) if is_external else stage("first", outputs=("source",))
                run = self.create(first, stage("next", inputs=("source",), dependencies=("first",)),
                                  mapping={"source": files("source.txt")})
                self.adapter.reset_mock()
                if not is_external:
                    def execute(request):
                        path.write_text("Produced original")
                        return self.adapter.execute.return_value

                    self.adapter.execute.side_effect = execute
                runner = SequentialOrchestrator(self.store, self.adapter)
                self.assertIs(runner.advance(run.id).status, AdvanceStatus.COMPLETED)
                path.write_text("changed")
                blocked = runner.advance(run.id)
                self.assertIs(blocked.status, AdvanceStatus.BLOCKED)
                self.assertIn("differs from its saved evidence", blocked.diagnostics)
                self.adapter.execute.assert_called_once()

    def test_two_projects_resolve_different_saved_bindings(self):
        common = plan(stage("first", inputs=("request",)))
        for index in (1, 2):
            with self.subTest(project=index):
                root = self.temporary / f"project-{index}"
                root.mkdir()
                name = f"request-{index}.txt"
                (root / name).touch()
                store = RunStore(root)
                run = store.create(common, artifact_mapping={"request": files(name)})
                result = SequentialOrchestrator(RunStore(root), self.adapter).advance(run.id)
                self.assertIs(result.status, AdvanceStatus.COMPLETED)
                request = self.adapter.execute.call_args.args[0]
                self.assertEqual(request.cwd, root)
                self.assertIn(name, request.prompt)
        self.assertEqual(self.adapter.execute.call_count, 2)

    def test_missing_check_then_failed_check_cannot_release_agent(self):
        run = self.create(stage("check", "deterministic_gate"), stage("next", dependencies=("check",)))
        missing = SequentialOrchestrator(self.store, self.adapter).advance(run.id)
        self.assertIs(missing.status, AdvanceStatus.BLOCKED)
        self.assertIs(self.store.inspect(run.id).stages["check"].status, StageStatus.PENDING)
        check = Mock(return_value=CheckResult(False, "check failed"))
        runner = SequentialOrchestrator(self.store, self.adapter, checks={"check": check})
        failed = runner.advance(run.id)
        self.assertIs(failed.status, AdvanceStatus.FAILED)
        self.assertEqual(failed.diagnostics, "check failed")
        self.assertIs(runner.advance(run.id).status, AdvanceStatus.BLOCKED)
        check.assert_called_once()
        self.adapter.execute.assert_not_called()

    def git(self, *args):
        result = subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                                 "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args],
                                cwd=self.root, capture_output=True, check=True, text=True, timeout=10)
        return result.stdout.strip()

    def test_review_requires_the_exact_clean_integrated_revision(self):
        self.git("init", "-q")
        (self.root / ".gitignore").write_text(".harness/\n")
        source = self.root / "example.txt"
        source.write_text("initial")
        self.git("add", ".gitignore", "example.txt")
        self.git("commit", "-qm", "Initial fixture")
        run = self.create(
            stage("integration", "deterministic_gate", inputs=("source-baseline",), outputs=("integrated-revision",)),
            stage("review", inputs=("integrated-revision",), dependencies=("integration",)),
            mapping={name: {"kind": "revision"} for name in ("source-baseline", "integrated-revision")},
        )
        runner = SequentialOrchestrator(self.store, self.adapter, checks=SDLC_CHECKS)
        self.assertIs(runner.advance(run.id).status, AdvanceStatus.COMPLETED)
        revision = self.git("rev-parse", "HEAD")
        self.assertEqual(self.store.inspect(run.id).stages["integration"].evidence["artifacts"]
                         ["integrated-revision"]["revision"], revision)
        source.write_text("dirty")
        self.assertIn("clean Git checkout", runner.advance(run.id).diagnostics)
        self.git("add", "example.txt")
        self.git("commit", "-qm", "Different fixture revision")
        self.assertIn("does not match", runner.advance(run.id).diagnostics)
        self.adapter.execute.assert_not_called()
        self.git("checkout", "-q", "--detach", revision)
        self.assertIs(runner.advance(run.id).status, AdvanceStatus.COMPLETED)
        self.assertIn(revision, self.adapter.execute.call_args.args[0].prompt)

    def cli(self, *args):
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            status = main(list(args))
        return status, stdout.getvalue().strip()

    def test_operator_cli_creates_inspects_and_advances_once_with_fake_adapter(self):
        manifest = self.root / "bindings.json"
        manifest.write_text(json.dumps({
            "change-request": files("request.md"), "proposal": files("proposal.md"),
            "specifications": files("spec.md"), "acceptance-criteria": files("criteria.md"),
        }))
        (self.root / "request.md").touch()
        def execute(request):
            for name in ("proposal.md", "spec.md", "criteria.md"):
                (request.cwd / name).write_text(name)
            return self.adapter.execute.return_value

        self.adapter.execute.side_effect = execute
        project = ("--project-root", str(self.root))
        with patch("harness.opencode.OpenCodeAdapter", return_value=self.adapter) as factory:
            status, run_id = self.cli("run", "create", *project, "--artifact-map", str(manifest))
            self.assertEqual(status, 0)
            status, snapshot = self.cli("run", "inspect", *project, run_id)
            self.assertEqual((status, json.loads(snapshot)["id"]), (0, run_id))
            factory.assert_not_called()
            status, outcome = self.cli("run", "advance", *project, run_id, "--timeout", "27")
            self.assertEqual((status, json.loads(outcome)["stage_id"]), (0, "requirements"))
            status, outcome = self.cli("run", "advance", *project, run_id)
            self.assertEqual((status, json.loads(outcome)["status"]), (1, "waiting_approval"))
        self.adapter.execute.assert_called_once()
        self.assertEqual(self.adapter.execute.call_args.args[0].timeout_seconds, 27)

    def test_plan_modes_invoke_neither_state_nor_backend(self):
        with patch("harness.__main__.RunStore") as store, patch("harness.opencode.OpenCodeAdapter") as adapter:
            for mode in ("opencode", "herdr"):
                with self.subTest(mode=mode):
                    self.assertEqual(self.cli("plan", "--mode", mode)[0], 0)
            store.assert_not_called()
            adapter.assert_not_called()
