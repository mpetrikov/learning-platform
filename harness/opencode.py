"""Run a single prompt using the qualified OpenCode CLI."""

import json
import math
import os
import re
import shutil
import subprocess
import time
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path
from tempfile import TemporaryFile

from .execution import ExecutionRequest, ExecutionResult, ExecutionStatus as Status


_AGENT_HEADER = re.compile(r"(\S(?:.*\S)?) \((all|primary|subagent)\)")
_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_PART_TYPES = {
    "tool_use": "tool", "step_start": "step-start", "step_finish": "step-finish",
    "text": "text", "reasoning": "reasoning",
}
_MAX_TIMEOUT_SECONDS = 86_400
_PROCESS_ERRORS = (OSError, OverflowError, RuntimeError, ValueError, subprocess.SubprocessError)
_RUN_TIMEOUT = "OpenCode run timed out; descendants or remote work may continue."
_UNCERTAIN_RUN = "The prompt may have been submitted and side effects may have occurred."
_PREFLIGHT_SIDE_EFFECTS = "No prompt was submitted, but preflight may have had side effects."


class _ProcessLaunchError(RuntimeError):
    """The runner failed before a child was started."""


class _ProcessError(RuntimeError):
    def __init__(self, message: str, stdout: bytes | None = None, stderr: bytes | None = None) -> None:
        super().__init__(message)
        self.stdout = stdout
        self.stderr = stderr


def _run_process(
    argv: list[str], *, cwd: Path, env: dict[str, str], timeout: float,
    stdin: int | None = None, input: bytes | None = None,
) -> subprocess.CompletedProcess[bytes]:
    start = time.monotonic()
    process = None
    try:
        # File-backed streams retain output even when communicate() reaches EOF on
        # both streams and its subsequent wait raises TimeoutExpired without output.
        with TemporaryFile() as stdout, TemporaryFile() as stderr:
            remaining = timeout - (time.monotonic() - start)
            if remaining <= 0:
                raise subprocess.TimeoutExpired(argv, timeout)
            process = subprocess.Popen(
                argv, cwd=cwd, env=env, stdin=subprocess.PIPE if input is not None else stdin,
                stdout=stdout, stderr=stderr,
            )
            failure = None
            with process:
                try:
                    process.communicate(input, timeout=max(0.0, timeout - (time.monotonic() - start)))
                except BaseException as exc:
                    try:
                        process.kill()
                    finally:
                        process.wait()
                    if not isinstance(exc, _PROCESS_ERRORS):
                        raise
                    failure = exc
            stdout.seek(0)
            stderr.seek(0)
            output, diagnostic_output = stdout.read(), stderr.read()
            if isinstance(failure, subprocess.TimeoutExpired):
                raise subprocess.TimeoutExpired(argv, timeout, output=output, stderr=diagnostic_output) from failure
            if failure is not None:
                raise _ProcessError(str(failure), output, diagnostic_output) from failure
            return subprocess.CompletedProcess(argv, process.returncode, output, diagnostic_output)
    except subprocess.TimeoutExpired:
        raise
    except _PROCESS_ERRORS as exc:
        if process is None:
            raise _ProcessLaunchError(str(exc)) from exc
        raise


def _diagnostics(*messages: str) -> str:
    return "\n".join(message.rstrip("\r\n") for message in messages if message)


def _decode(data: bytes | str | None) -> str:
    return data.decode("utf-8", errors="replace") if isinstance(data, bytes) else data or ""


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"Not a JSON value: {value}")


def _error_message(error: object) -> str:
    if isinstance(error, str) and error.strip():
        return error
    if isinstance(error, dict):
        data = error.get("data", {})
        if isinstance(data, dict):
            fields = ((error, "message"), (data, "message"), (error, "name"))
            if all(key not in fields_map or isinstance(fields_map[key], str) for fields_map, key in fields):
                for fields_map, key in fields:
                    value = fields_map.get(key, "")
                    if value.strip():
                        return value
    raise ValueError("Malformed run error")


def _has_numbers(data: object, *keys: str) -> bool:
    if not isinstance(data, dict):
        return False
    return all(
        type(value := data.get(key)) is int or (type(value) is float and math.isfinite(value))
        for key in keys
    )


def _valid_tool_part(part: dict[str, object]) -> bool:
    state = part.get("state")
    if (
        not all(isinstance(part.get(key), str) for key in ("tool", "callID"))
        or not isinstance(state, dict)
        or not isinstance(state.get("input"), dict)
        or not _has_numbers(state.get("time"), "start", "end")
    ):
        return False
    if state.get("status") == "completed":
        return (
            isinstance(state.get("output"), str) and isinstance(state.get("title"), str)
            and isinstance(state.get("metadata"), dict)
        )
    return state.get("status") == "error" and isinstance(state.get("error"), str)


def _run_part(kind: str, event: dict[str, object]) -> dict:
    part = event.get("part")
    if (
        not isinstance(part, dict) or part.get("type") != _PART_TYPES[kind]
        or not all(isinstance(part.get(key), str) for key in ("id", "messageID", "sessionID"))
    ):
        raise ValueError("Malformed event part")
    if kind in ("text", "reasoning"):
        if not isinstance(part.get("text"), str) or not _has_numbers(part.get("time"), "start", "end"):
            raise ValueError("Malformed completed text or reasoning part")
    elif kind == "step_finish":
        tokens = part.get("tokens")
        if (
            not isinstance(part.get("reason"), str) or not _has_numbers(part, "cost")
            or not isinstance(tokens, dict) or not _has_numbers(tokens, "input", "output", "reasoning")
            or not _has_numbers(tokens.get("cache"), "read", "write")
        ):
            raise ValueError("Malformed completed step part")
    elif kind == "tool_use" and not _valid_tool_part(part):
        raise ValueError("Malformed completed or failed tool part")
    return part


def _normalize(
    stdout: bytes | str | None, stderr: bytes | str | None, exit_code: int | None,
    role: str, preflight_diagnostics: str, *, timed_out: bool = False, process_error: str | None = None,
) -> ExecutionResult:
    fragments: list[str] = []
    errors: list[str] = []
    session_ids: set[str] = set()
    malformed = None
    usable = False
    lines = stdout.split("\n") if isinstance(stdout, str) else (stdout or b"").split(b"\n")
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            record = line.decode("utf-8") if isinstance(line, bytes) else line
            event = json.loads(record, parse_constant=_reject_json_constant)
            if not isinstance(event, dict) or not isinstance(kind := event.get("type"), str) or not kind.strip():
                raise ValueError("Not an event envelope")
            if kind == "error":
                errors.append(_error_message(event.get("error")))
            elif kind in _PART_TYPES:
                part = _run_part(kind, event)
                if kind == "text":
                    fragments.append(part["text"])
                usable |= kind in ("text", "step_finish")
            else:
                continue
            # v1.19.6 emits sessionID for the active run, but no actual model
            # or reliably complete usage and cost totals.
            session_id = event.get("sessionID")
            if isinstance(session_id, str) and session_id.strip():
                session_ids.add(session_id)
        except (ValueError, RecursionError):
            if malformed is None:
                malformed = number

    stderr = _decode(stderr)
    fallback = any(
        re.fullmatch(
            rf'!\s+agent "{re.escape(role)}" (?:not found|is a subagent, not a primary agent)'
            r"\. Falling back to default agent", line.strip(),
        )
        for line in _ANSI.sub("", stderr).splitlines()
    )
    if fallback:
        errors.append("OpenCode reported an agent fallback after launch.")
    if exit_code not in (None, 0):
        errors.append(f"OpenCode run exited with code {exit_code}.")
    if process_error is not None:
        errors.append(f"OpenCode run failed in the process runner: {process_error}")
    if timed_out:
        status = Status.TIMEOUT
        errors.append(_RUN_TIMEOUT)
    elif errors:
        status = Status.EXECUTION_FAILURE
    elif malformed is not None:
        status = Status.INVALID_RESPONSE
    elif not usable:
        status = Status.INVALID_RESPONSE
        errors.append("OpenCode returned no usable execution events.")
    else:
        status = Status.SUCCESS
    if malformed is not None and not timed_out:
        errors.append(f"Malformed OpenCode event on stdout line {malformed}.")
    if status is not Status.SUCCESS:
        errors.append(_UNCERTAIN_RUN)
    return ExecutionResult(
        status, 0, text="".join(fragments), exit_code=exit_code,
        diagnostics=_diagnostics(preflight_diagnostics, stderr, *errors),
        session_id=next(iter(session_ids)) if len(session_ids) == 1 else None,
    )


def _validate(request: ExecutionRequest) -> tuple[Path, bytes]:
    if not isinstance(request.role, str) or not request.role.strip() or any(c in request.role for c in "\0\r\n"):
        raise ValueError("The role must be a nonblank agent name on one line.")
    if not isinstance(request.prompt, str) or not request.prompt.strip():
        raise ValueError("The prompt must not be blank.")
    if request.model is not None:
        provider, _, model = request.model.partition("/") if isinstance(request.model, str) else ("", "", "")
        if not provider or not model or any(c.isspace() or c == "\0" for c in provider + model):
            raise ValueError("The model override must be in provider/model form.")
    cwd = Path(request.cwd).resolve(strict=True)
    if not cwd.is_dir():
        raise ValueError(f"The workspace is not a directory: {cwd}")
    return cwd, request.prompt.encode("utf-8")


def _executable_identity(path: Path) -> tuple[int, int, int, int]:
    info = path.stat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


class OpenCodeAdapter:
    def __init__(
        self,
        executable: str | Path = "opencode",
        *,
        runner: Callable[..., subprocess.CompletedProcess[bytes]] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._executable = executable
        self._runner = _run_process if runner is None else partial(runner, capture_output=True)
        self._clock = clock

    @staticmethod
    def validate_timeout(timeout_seconds: float) -> None:
        if type(timeout_seconds) not in (int, float) or not 0 < timeout_seconds <= _MAX_TIMEOUT_SECONDS:
            raise ValueError(f"The timeout must be greater than 0 and at most {_MAX_TIMEOUT_SECONDS} seconds.")

    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        start = self._clock()
        result = self._execute(request, start)
        return replace(result, duration_seconds=self._clock() - start)

    def _execute(self, request: ExecutionRequest, start: float) -> ExecutionResult:
        try:
            self.validate_timeout(request.timeout_seconds)
            cwd, prompt = _validate(request)
        except (OSError, OverflowError, RuntimeError, TypeError, ValueError) as exc:
            return ExecutionResult(Status.INVALID_REQUEST, 0, diagnostics=str(exc))

        env = os.environ.copy()
        env.pop("PWD", None)  # Local run otherwise prefers PWD over its actual cwd.
        diagnostics = ""
        preflight_invoked = False
        run_invoked = False

        def remaining_budget() -> float:
            return request.timeout_seconds - (self._clock() - start)

        try:
            name = str(self._executable.absolute()) if isinstance(self._executable, Path) else self._executable
            found = shutil.which(name, path=env.get("PATH"))
            if found is None:
                raise FileNotFoundError(f"Executable {name!r} is not available; install OpenCode or specify its path.")
            executable = Path(found).resolve(strict=True)
            executable_identity = _executable_identity(executable)
            workspace_identity = cwd.stat()

            def invoke(args: list[str], data: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
                nonlocal preflight_invoked, run_invoked
                argv = [str(executable), *args]
                remaining = remaining_budget()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(argv, request.timeout_seconds)
                stdin = {"stdin": subprocess.DEVNULL} if data is None else {"input": data}
                run_invoked = data is not None
                preflight_invoked = True
                try:
                    return self._runner(argv, cwd=cwd, env=env, timeout=remaining, **stdin)
                except (subprocess.TimeoutExpired, _ProcessLaunchError, _ProcessError):
                    raise
                except _PROCESS_ERRORS as exc:
                    # An injected runner may fail after creating the process. Without
                    # evidence of a launch failure, do not assume the prompt was unsent.
                    raise _ProcessError(str(exc)) from exc

            listing = invoke(["agent", "list"])
            diagnostics = _decode(listing.stderr)
            if remaining_budget() <= 0:
                raise subprocess.TimeoutExpired(listing.args, request.timeout_seconds)
            if listing.returncode != 0:
                return ExecutionResult(
                    Status.EXECUTION_FAILURE, 0, exit_code=listing.returncode,
                    diagnostics=_diagnostics("OpenCode agent list failed.", _PREFLIGHT_SIDE_EFFECTS, diagnostics),
                )
            try:
                headers = [
                    match.groups() for line in listing.stdout.decode("utf-8").split("\n")
                    if (match := _AGENT_HEADER.fullmatch(line.removesuffix("\r")))
                ]
            except UnicodeDecodeError:
                headers = []
            modes = {mode for name, mode in headers if name == request.role}
            if not headers or len(modes) > 1:
                return ExecutionResult(
                    Status.INVALID_RESPONSE, 0, exit_code=listing.returncode,
                    diagnostics=_diagnostics("Unrecognized or inconsistent OpenCode agent listing.", diagnostics),
                )
            if not modes.intersection({"all", "primary"}):
                return ExecutionResult(
                    Status.ROLE_UNAVAILABLE, 0, exit_code=listing.returncode,
                    diagnostics=_diagnostics(f"OpenCode role {request.role!r} is not runnable as a primary agent.", diagnostics),
                )

            if (
                _executable_identity(executable) != executable_identity
                or not os.path.samestat(cwd.stat(), workspace_identity)
            ):
                raise OSError("The OpenCode executable or workspace changed after preflight; prompt not submitted.")

            # Bind values to their options so names beginning with '-' cannot become flags.
            args = ["run", f"--agent={request.role}", "--format", "json"]
            if request.model is not None:
                args.append(f"--model={request.model}")
            completed = invoke(args, prompt)
            timed_out = remaining_budget() <= 0
        except subprocess.TimeoutExpired as exc:
            if run_invoked:
                return _normalize(exc.stdout, exc.stderr, None, request.role, diagnostics, timed_out=True)
            return ExecutionResult(
                Status.TIMEOUT, 0, diagnostics=_diagnostics(
                    "OpenCode timed out before prompt launch; no prompt was submitted.", diagnostics, _decode(exc.stderr),
                    "Preflight may have had side effects." if preflight_invoked else "",
                ),
            )
        except _ProcessError as exc:
            if run_invoked:
                return _normalize(exc.stdout, exc.stderr, None, request.role, diagnostics, process_error=str(exc))
            return ExecutionResult(
                Status.EXECUTION_FAILURE, 0, diagnostics=_diagnostics(
                    "OpenCode agent list failed.", _PREFLIGHT_SIDE_EFFECTS, diagnostics, _decode(exc.stderr), str(exc),
                ),
            )
        except (OSError, RuntimeError, ValueError) as exc:
            return ExecutionResult(Status.LAUNCH_FAILURE, 0, diagnostics=_diagnostics(str(exc), diagnostics))

        return _normalize(completed.stdout, completed.stderr, completed.returncode, request.role, diagnostics, timed_out=timed_out)
