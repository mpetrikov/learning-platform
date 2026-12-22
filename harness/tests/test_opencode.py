import json
import os
import subprocess
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, Mock, patch

from harness.execution import ExecutionRequest, ExecutionStatus as Status
from harness.opencode import OpenCodeAdapter


def completed(stdout=b"", stderr=b"", returncode=0):
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


def records(*events):
    return b"".join((json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8") for event in events)


def event(kind, **data):
    # OpenCode v1.19.6 run.ts: emit() writes these fields for the active session.
    return {"type": kind, "timestamp": 1700000000000, "sessionID": "ses_test", **data}


def text_event(text, **data):
    return event("text", part=part("text", text=text, time=part_time()), **data)


def part(kind, **data):
    return {"type": kind, "id": "prt_test", "sessionID": "ses_test", "messageID": "msg_test", **data}


def part_time():
    return {"start": 1700000000000, "end": 1700000000001}


def tool_part(status):
    result = {"output": "result", "title": "Tool", "metadata": {}} if status == "completed" else {"error": "tool failed"}
    return part("tool", callID="call_test", tool="read", state={
        "status": status, "input": {}, "time": part_time(), **result,
    })


def step_finish_part(count=0, cost=0):
    return part("step-finish", reason="stop", cost=cost, tokens={
        "input": count, "output": count, "reasoning": 0, "cache": {"read": 0, "write": 0},
    })


class OpenCodeTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.executable = root / "opencode"
        self.executable.touch()
        self.which = self.enterContext(patch("harness.opencode.shutil.which", return_value=str(self.executable)))
        self.runner = Mock()
        self.adapter = OpenCodeAdapter(runner=self.runner)
        self.request = ExecutionRequest("architect", "  Español ☃\n第二行\r\n", root, 5)

    def test_both_commands_share_launch_context_and_only_run_gets_prompt(self):
        env = {
            "PWD": "/stale/path",
            "PATH": "/custom/bin",
            "OPENCODE_CONFIG": "config-override.jsonc",
            "OPENCODE_CONFIG_CONTENT": '{"default_agent":"architect"}',
            "OPENCODE_PERMISSION": '{"edit":"deny"}',
        }
        expected_env = {key: value for key, value in env.items() if key != "PWD"}
        for model in (None, "provider/group/model"):
            with self.subTest(model=model), patch.dict(os.environ, env, clear=True):
                self.runner.reset_mock(side_effect=True)
                self.runner.side_effect = [completed(b"architect (all)\r\n  []\r\n"), completed()]
                self.adapter.execute(replace(self.request, model=model))
                preflight, run = self.runner.call_args_list
                self.which.assert_called_with("opencode", path=env["PATH"])
                self.assertEqual(preflight.args[0], [str(self.executable), "agent", "list"])
                expected = [str(self.executable), "run", "--agent=architect", "--format", "json"]
                if model is not None:
                    expected.append(f"--model={model}")
                self.assertEqual(run.args[0], expected)
                for call in (preflight, run):
                    self.assertEqual(call.kwargs["cwd"], self.request.cwd)
                    self.assertEqual(call.kwargs["env"], expected_env)
                    self.assertFalse(call.kwargs.get("shell", False))
                self.assertEqual(preflight.kwargs["stdin"], subprocess.DEVNULL)
                self.assertNotIn("input", preflight.kwargs)
                self.assertEqual(run.kwargs["input"], b"  Espa\xc3\xb1ol \xe2\x98\x83\n\xe7\xac\xac\xe4\xba\x8c\xe8\xa1\x8c\r\n")

    def test_invalid_requests_do_not_launch(self):
        for fields in (
            {"role": " "}, {"prompt": "\n"}, {"cwd": self.executable},
            {"cwd": self.request.cwd / "missing"}, {"timeout_seconds": 0},
            {"timeout_seconds": -1}, {"timeout_seconds": float("nan")},
            {"timeout_seconds": float("inf")}, {"timeout_seconds": True},
            {"timeout_seconds": 86_401},
            {"model": "provider"}, {"model": "provider/"}, {"model": "/model"},
            {"model": "provider/ "},
        ):
            with self.subTest(fields=fields):
                self.assertIs(self.adapter.execute(replace(self.request, **fields)).status, Status.INVALID_REQUEST)
        self.runner.assert_not_called()

    def test_only_an_exact_runnable_role_can_launch(self):
        for listing, status in (
            (b"chief-architect (primary)\n  architect (all)\n", Status.ROLE_UNAVAILABLE),
            (b"architect (subagent)\n", Status.ROLE_UNAVAILABLE),
            (b"{\"architect\": true}\n", Status.INVALID_RESPONSE),
            (b"architect (all)\narchitect (subagent)\n", Status.INVALID_RESPONSE),
        ):
            with self.subTest(listing=listing):
                self.runner.reset_mock()
                self.runner.return_value = completed(listing)
                self.assertIs(self.adapter.execute(self.request).status, status)
                self.runner.assert_called_once()
                self.assertNotIn("input", self.runner.call_args.kwargs)

        self.runner.reset_mock()
        self.runner.side_effect = [completed(b"architect (primary)\n"), completed()]
        self.adapter.execute(self.request)
        self.assertEqual(self.runner.call_count, 2)

    def test_changed_executable_blocks_prompt_even_after_eligible_listing(self):
        def change_launcher(*args, **kwargs):
            replacement = self.executable.with_name("replacement")
            replacement.touch()
            replacement.replace(self.executable)
            return completed(b"architect (all)\n")

        self.runner.side_effect = change_launcher
        result = self.adapter.execute(self.request)
        self.assertIs(result.status, Status.LAUNCH_FAILURE)
        self.assertIn("changed after preflight", result.diagnostics)
        self.runner.assert_called_once()
        self.assertNotIn("input", self.runner.call_args.kwargs)

    def run_with_output(self, stdout=b"", stderr=b"", returncode=0):
        self.runner.side_effect = [completed(b"architect (all)\n"), completed(stdout, stderr, returncode)]
        return self.adapter.execute(self.request)

    def test_preserves_ordered_text_among_interleaved_events(self):
        result = self.run_with_output(records(
            event("step_start", part=part("step-start")),
            text_event("  First\n"),
            event("tool_use", part=tool_part("error")),
            event("reasoning", part=part("reasoning", text="thinking", time=part_time())),
            event("future_event", sessionID="ses_future", payload="not response text"),
            text_event("第二 ☃  "),
        ), stderr=b"cli diagnostic\n")
        self.assertIs(result.status, Status.SUCCESS)
        self.assertEqual(result.text, "  First\n第二 ☃  ")
        self.assertEqual(result.diagnostics, "cli diagnostic")
        self.assertEqual(result.session_id, "ses_test")

    def test_completed_tool_only_step_is_usable(self):
        result = self.run_with_output(records(
            event("tool_use", part=tool_part("completed")),
            event("step_finish", part=step_finish_part()),
        ))
        self.assertIs(result.status, Status.SUCCESS)
        self.assertEqual(result.text, "")

    def test_unusable_and_malformed_streams_fail_with_diagnostics(self):
        for stdout in (
            b"", records(event("step_start", part=part("step-start"))),
            b"not JSON\n", b"\xff\n", b"[1, 2]\n", b'{"type":""}\n',
            records(event("text", part={"text": 123})), records(event("step_finish", part={})),
        ):
            with self.subTest(stdout=stdout):
                result = self.run_with_output(stdout)
                self.assertIs(result.status, Status.INVALID_RESPONSE)
                self.assertTrue(result.diagnostics)
        result = self.run_with_output(records(text_event("partial")) + b"malformed\n")
        self.assertIs(result.status, Status.INVALID_RESPONSE)
        self.assertEqual(result.text, "partial")
        self.assertIn("line 2", result.diagnostics)

    def test_malformed_recognized_events_cannot_supply_session_metadata(self):
        with_session = text_event("valid response")
        for malformed in (
            event("text", part=part("reasoning", text="wrong kind", time=part_time())),
            event("reasoning", part=part("reasoning", text=123, time=part_time())),
            event("reasoning", part=part("reasoning", text="unfinished", time={"start": 1})),
            event("step_start", part=part("step-start", messageID=None)),
            event("step_finish", part=part("step-finish", reason="stop", cost=0, tokens={})),
            event("tool_use", part=tool_part("running")),
            event("tool_use", part={**tool_part("completed"), "callID": None}),
            event("tool_use", part=part("tool", tool="read", callID="call_test", state={"status": "completed"})),
            event("error"), event("error", error=[]), event("error", error={"message": {"secret": "omitted"}}),
        ):
            with self.subTest(malformed=malformed):
                malformed["sessionID"] = "ses_malformed"
                result = self.run_with_output(records(with_session, malformed))
                self.assertIs(result.status, Status.INVALID_RESPONSE)
                self.assertEqual(result.text, "valid response")
                self.assertEqual(result.session_id, "ses_test")
                self.assertIn("Malformed OpenCode event on stdout line 2", result.diagnostics)
                self.assertNotIn("secret", result.diagnostics)

    def test_nonzero_exit_preserves_partial_text_and_stderr(self):
        result = self.run_with_output(records(text_event("partial")) + b"{broken", b"provider diagnostic", 7)
        self.assertIs(result.status, Status.EXECUTION_FAILURE)
        self.assertEqual(result.exit_code, 7)
        self.assertEqual(result.text, "partial")
        self.assertIn("provider diagnostic", result.diagnostics)

    def test_zero_exit_with_run_error_is_execution_failure(self):
        result = self.run_with_output(records(
            text_event("partial"), event("error", error={"name": "APIError", "data": {"message": "provider failed"}}),
        ))
        self.assertIs(result.status, Status.EXECUTION_FAILURE)
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(result.text, "partial")
        self.assertIn("provider failed", result.diagnostics)

    def test_direct_error_message_excludes_other_error_fields(self):
        result = self.run_with_output(records(event("error", error={
            "message": "request rejected", "data": {"responseBody": "private provider response"},
        })))
        self.assertIs(result.status, Status.EXECUTION_FAILURE)
        self.assertEqual(result.session_id, "ses_test")
        self.assertIn("request rejected", result.diagnostics)
        self.assertNotIn("private provider response", result.diagnostics)

    def test_colored_fallback_warning_overrides_success(self):
        for reason in (b"not found", b"is a subagent, not a primary agent"):
            with self.subTest(reason=reason):
                warning = b'\x1b[93m\x1b[1m! \x1b[0m agent "architect" ' + reason + b". Falling back to default agent\n"
                result = self.run_with_output(records(text_event("fallback text")), stderr=warning)
                self.assertIs(result.status, Status.EXECUTION_FAILURE)
                self.assertEqual(result.text, "fallback text")
                self.assertIn("The prompt may have been submitted", result.diagnostics)

    def test_requested_model_and_step_counters_do_not_establish_attempt_totals(self):
        self.request = replace(self.request, model="provider/requested")
        for count, cost in ((0, 0), (27, 0.0001)):
            with self.subTest(count=count, cost=cost):
                result = self.run_with_output(records(
                    event("step_finish", part=step_finish_part(count, cost)),
                    # Session updates are not emitted as run events; any such record cannot substantiate totals.
                    event("session.updated", sessionID="ses_unrelated", properties={"info": {"cost": 10, "tokens": 200}}),
                ))
                self.assertIs(result.status, Status.SUCCESS)
                self.assertEqual(result.session_id, "ses_test")
                self.assertIsNone(result.actual_model)
                self.assertIsNone(result.token_usage)
                self.assertIsNone(result.cost)
                self.assertIn("--model=provider/requested", self.runner.call_args.args[0])

    def test_missing_invalid_or_conflicting_session_ids_do_not_change_success(self):
        without_id = text_event("first")
        del without_id["sessionID"]
        for events in (
            (without_id,), (text_event("first", sessionID=123),),
            (text_event("first"), text_event("second", sessionID="ses_conflict")),
        ):
            with self.subTest(events=events):
                result = self.run_with_output(records(*events))
                self.assertIs(result.status, Status.SUCCESS)
                self.assertIsNone(result.session_id)

    def test_session_id_survives_failure_but_cannot_itself_make_a_run_usable(self):
        result = self.run_with_output(records(event("error", error={"name": "APIError"})), returncode=1)
        self.assertIs(result.status, Status.EXECUTION_FAILURE)
        self.assertEqual(result.session_id, "ses_test")
        result = self.run_with_output(records(event("step_start", part=part("step-start"))))
        self.assertIs(result.status, Status.INVALID_RESPONSE)
        self.assertEqual(result.session_id, "ses_test")

    def use_clock(self, *times):
        self.adapter = OpenCodeAdapter(runner=self.runner, clock=Mock(side_effect=times))

    def test_early_rejection_and_launch_failure_have_elapsed_duration(self):
        self.use_clock(10, 10.25)
        rejected = self.adapter.execute(replace(self.request, prompt=" "))
        self.assertIs(rejected.status, Status.INVALID_REQUEST)
        self.assertEqual(rejected.duration_seconds, 0.25)
        self.runner.assert_not_called()

        adapter = OpenCodeAdapter(clock=Mock(side_effect=[20, 21, 21.75]))
        with patch("harness.opencode.subprocess.Popen", side_effect=OSError("start failed")) as launch:
            failed = adapter.execute(self.request)
        self.assertIs(failed.status, Status.LAUNCH_FAILURE)
        self.assertEqual(failed.duration_seconds, 1.75)
        self.assertIn("start failed", failed.diagnostics)
        launch.assert_called_once()

    def test_prompt_launch_failure_after_successful_preflight_does_not_retry(self):
        preflight = MagicMock()
        preflight.returncode = 0

        def start(argv, *, stdout, **kwargs):
            if argv[1:] == ["agent", "list"]:
                stdout.write(b"architect (all)\n")
                return preflight
            raise PermissionError("prompt process creation denied")

        with patch("harness.opencode.subprocess.Popen", side_effect=start) as launch:
            result = OpenCodeAdapter().execute(self.request)

        self.assertIs(result.status, Status.LAUNCH_FAILURE)
        self.assertIn("prompt process creation denied", result.diagnostics)
        self.assertEqual(
            [call.args[0][1:] for call in launch.call_args_list],
            [["agent", "list"], ["run", "--agent=architect", "--format", "json"]],
        )

    def test_failure_after_process_creation_is_not_a_launch_failure(self):
        preflight, run = MagicMock(), MagicMock()
        preflight.returncode = 0

        def start(argv, *, stdout, stderr, **kwargs):
            if argv[1:] == ["agent", "list"]:
                stdout.write(b"architect (all)\n")
                return preflight
            stdout.write(records(text_event("partial")))
            stderr.write(b"runner diagnostic\n")
            return run

        run.communicate.side_effect = OSError("stdin communication failed")
        with patch("harness.opencode.subprocess.Popen", side_effect=start) as launch:
            result = OpenCodeAdapter().execute(self.request)
        self.assertIs(result.status, Status.EXECUTION_FAILURE)
        self.assertEqual(result.text, "partial")
        self.assertEqual(result.session_id, "ses_test")
        self.assertIn("runner diagnostic", result.diagnostics)
        self.assertIn("stdin communication failed", result.diagnostics)
        self.assertIn("The prompt may have been submitted and side effects may have occurred", result.diagnostics)
        run.kill.assert_called_once()
        run.wait.assert_called_once()
        self.assertEqual(launch.call_count, 2)

    def test_injected_runner_failure_does_not_assume_the_prompt_was_unsent(self):
        self.runner.side_effect = [completed(b"architect (all)\n"), OSError("unknown process state")]
        result = self.adapter.execute(self.request)
        self.assertIs(result.status, Status.EXECUTION_FAILURE)
        self.assertIn("The prompt may have been submitted", result.diagnostics)
        self.assertEqual(self.runner.call_count, 2)

    def test_missing_executable_reports_launch_failure_without_invoking_runner(self):
        self.which.return_value = None
        result = self.adapter.execute(self.request)
        self.assertIs(result.status, Status.LAUNCH_FAILURE)
        self.assertIn("install OpenCode or specify its path", result.diagnostics)
        self.runner.assert_not_called()

    def test_success_uses_one_budget_and_measures_total_elapsed_time(self):
        self.use_clock(40, 41, 42, 43, 44, 44.5)
        result = self.run_with_output(records(text_event("done")))
        self.assertIs(result.status, Status.SUCCESS)
        self.assertEqual(result.duration_seconds, 4.5)
        self.assertEqual([call.kwargs["timeout"] for call in self.runner.call_args_list], [4, 2])

    def test_successful_runner_result_at_or_after_deadline_is_a_timeout(self):
        for returned in (45, 46):
            with self.subTest(returned=returned):
                self.use_clock(40, 41, 42, 43, returned, returned + 0.25)
                self.runner.reset_mock()
                self.runner.side_effect = [
                    completed(b"architect (all)\n", b"preflight diagnostic\n"),
                    completed(records(text_event("late result")), b"run diagnostic\n"),
                ]
                result = self.adapter.execute(self.request)
                self.assertIs(result.status, Status.TIMEOUT)
                self.assertEqual(result.duration_seconds, returned + 0.25 - 40)
                self.assertEqual(result.exit_code, 0)
                self.assertEqual(result.text, "late result")
                self.assertEqual(result.session_id, "ses_test")
                self.assertIn("preflight diagnostic\nrun diagnostic", result.diagnostics)
                self.assertEqual(self.runner.call_count, 2)

    def test_large_timeouts_are_rejected_before_launch_and_upper_bound_is_supported(self):
        for timeout in (86_401, 1e308, 10**1000):
            with self.subTest(timeout_type=type(timeout), overflows_float=timeout > 1e308):
                result = self.adapter.execute(replace(self.request, timeout_seconds=timeout))
                self.assertIs(result.status, Status.INVALID_REQUEST)
                self.assertIn("at most 86400 seconds", result.diagnostics)
        self.runner.assert_not_called()
        self.request = replace(self.request, timeout_seconds=86_400)
        result = self.run_with_output(records(text_event("done")))
        self.assertIs(result.status, Status.SUCCESS)

    def test_real_child_timeout_preserves_output_after_streams_close_and_reaps_child(self):
        helper = """
import os
import sys
import time

if sys.argv[1:] == ['agent', 'list']:
    print('architect (all)')
else:
    sys.stdin.buffer.read()
    sys.stdout.buffer.write(%r)
    sys.stdout.flush()
    sys.stderr.write('diagnostic before closing streams\\n')
    sys.stderr.flush()
    os.close(sys.stdout.fileno())
    os.close(sys.stderr.fileno())
    time.sleep(30)
""" % records(text_event("response before closing streams"))
        popen = subprocess.Popen
        children = []

        def clean_up(child):
            if child.poll() is None:
                child.kill()
                child.wait()

        def start(argv, **kwargs):
            child = popen([sys.executable, "-I", "-c", helper, *argv[1:]], **kwargs)
            self.addCleanup(clean_up, child)
            children.append(child)
            return child

        with patch("harness.opencode.subprocess.Popen", side_effect=start):
            result = OpenCodeAdapter().execute(replace(self.request, timeout_seconds=2))
        self.assertIs(result.status, Status.TIMEOUT)
        self.assertEqual(result.text, "response before closing streams")
        self.assertEqual(result.session_id, "ses_test")
        self.assertIn("diagnostic before closing streams", result.diagnostics)
        self.assertEqual(len(children), 2)
        self.assertNotIn(children[1].returncode, (None, 0))
        if os.name == "posix":
            with self.assertRaises(ChildProcessError):
                os.waitpid(children[1].pid, os.WNOHANG)

    def test_preflight_timeout_does_not_submit_the_prompt(self):
        self.use_clock(50, 51, 56)
        self.runner.side_effect = subprocess.TimeoutExpired(
            "agent list", 4, output=b"architect (all)\n", stderr=b"preflight partial\n",
        )
        result = self.adapter.execute(self.request)
        self.assertIs(result.status, Status.TIMEOUT)
        self.assertEqual(result.duration_seconds, 6)
        self.assertIn("no prompt was submitted", result.diagnostics)
        self.assertIn("preflight partial", result.diagnostics)
        self.assertIsNone(result.session_id)
        self.runner.assert_called_once()

    def test_budget_exhaustion_during_or_after_preflight_never_launches_prompt(self):
        for times in ((60, 61, 65, 66), (60, 61, 64, 65, 66)):
            with self.subTest(times=times):
                self.use_clock(*times)
                self.runner.reset_mock()
                self.runner.return_value = completed(b"architect (all)\n")
                result = self.adapter.execute(self.request)
                self.assertIs(result.status, Status.TIMEOUT)
                self.assertEqual(result.duration_seconds, 6)
                self.assertIn("no prompt was submitted", result.diagnostics)
                self.runner.assert_called_once()

    def test_run_timeout_preserves_complete_records_without_assuring_cancellation(self):
        self.use_clock(70, 71, 72, 73, 77)
        self.runner.side_effect = [
            completed(b"architect (all)\n"),
            subprocess.TimeoutExpired(
                "run", 2, output=records(text_event("Partial ☃\n")) + b'{"type":"text","part":{"text":"\xe2',
                stderr=b"partial diagnostic\xff\n",
            ),
        ]
        result = self.adapter.execute(self.request)
        self.assertIs(result.status, Status.TIMEOUT)
        self.assertEqual(result.duration_seconds, 7)
        self.assertEqual(result.text, "Partial ☃\n")
        self.assertEqual(result.session_id, "ses_test")
        self.assertIsNone(result.exit_code)
        self.assertIsNone(result.token_usage)
        self.assertIsNone(result.cost)
        self.assertIn("partial diagnostic\ufffd", result.diagnostics)
        self.assertIn("descendants or remote work may continue", result.diagnostics)
        self.assertEqual(self.runner.call_count, 2)
        self.assertEqual(self.runner.call_args.kwargs["timeout"], 2)
