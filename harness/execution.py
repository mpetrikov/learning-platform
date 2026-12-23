"""Backend-neutral contract for one prompt execution."""

import math
from collections.abc import Mapping
from dataclasses import asdict, dataclass, fields
from enum import Enum
from pathlib import Path
from typing import Protocol, runtime_checkable


class ExecutionStatus(str, Enum):
    SUCCESS = "success"
    INVALID_REQUEST = "invalid_request"
    ROLE_UNAVAILABLE = "role_unavailable"
    LAUNCH_FAILURE = "launch_failure"
    TIMEOUT = "timeout"
    EXECUTION_FAILURE = "execution_failure"
    INVALID_RESPONSE = "invalid_response"


@dataclass(frozen=True)
class ExecutionRequest:
    role: str
    prompt: str
    cwd: Path
    timeout_seconds: float
    model: str | None = None


@dataclass(frozen=True)
class TokenUsage:
    input: int | None = None
    output: int | None = None
    reasoning: int | None = None
    cache_read: int | None = None
    cache_write: int | None = None


@dataclass(frozen=True)
class ExecutionCost:
    amount: float
    currency: str


@dataclass(frozen=True)
class ExecutionResult:
    status: ExecutionStatus
    duration_seconds: float
    text: str = ""
    diagnostics: str = ""
    exit_code: int | None = None
    session_id: str | None = None
    actual_model: str | None = None
    token_usage: TokenUsage | None = None
    cost: ExecutionCost | None = None


def _finite_nonnegative(value: object) -> bool:
    try:
        return type(value) in (int, float) and value >= 0 and math.isfinite(value)
    except OverflowError:
        return False


def validate_execution_evidence(value: object) -> ExecutionStatus:
    """Validate the serialized backend-neutral result and return its outcome."""
    if not isinstance(value, dict) or value.keys() != {item.name for item in fields(ExecutionResult)}:
        raise ValueError("Expected a complete execution result")
    status = value["status"]
    if type(status) not in (str, ExecutionStatus):
        raise ValueError("Invalid execution result status")
    status = ExecutionStatus(status)
    if (
        not _finite_nonnegative(value["duration_seconds"])
        or any(not isinstance(value[key], str) for key in ("text", "diagnostics"))
        or any(value[key] is not None and not isinstance(value[key], str) for key in ("session_id", "actual_model"))
        or (value["exit_code"] is not None and type(value["exit_code"]) is not int)
    ):
        raise ValueError("Invalid execution result fields")
    usage = value["token_usage"]
    if usage is not None and (
        not isinstance(usage, dict) or usage.keys() != {item.name for item in fields(TokenUsage)}
        or any(count is not None and (type(count) is not int or count < 0) for count in usage.values())
    ):
        raise ValueError("Invalid execution token usage")
    cost = value["cost"]
    if cost is not None and (
        not isinstance(cost, dict) or cost.keys() != {"amount", "currency"}
        or not _finite_nonnegative(cost["amount"])
        or not isinstance(cost["currency"], str) or not cost["currency"].strip()
    ):
        raise ValueError("Invalid execution cost")
    return status


def execution_evidence(result: object) -> Mapping[str, object]:
    """Accept a typed adapter result before exposing it to orchestration."""
    if (
        not isinstance(result, ExecutionResult) or type(result.status) is not ExecutionStatus
        or (result.token_usage is not None and not isinstance(result.token_usage, TokenUsage))
        or (result.cost is not None and not isinstance(result.cost, ExecutionCost))
    ):
        raise ValueError("Adapter must return a typed execution result")
    evidence = asdict(result)
    validate_execution_evidence(evidence)
    return evidence


class ExecutionAdapter(Protocol):
    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        """Execute one prompt and return its outcome and available attempt metadata."""
        ...


@runtime_checkable
class AdapterTimeoutValidation(Protocol):
    def validate_timeout(self, timeout_seconds: float) -> None:
        """Raise ValueError for unsupported timeouts without starting work."""
        ...
