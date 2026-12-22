"""Backend-neutral contract for one prompt execution."""

from dataclasses import dataclass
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


class ExecutionAdapter(Protocol):
    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        """Execute one prompt and return its outcome and available attempt metadata."""
        ...


@runtime_checkable
class AdapterTimeoutValidation(Protocol):
    def validate_timeout(self, timeout_seconds: float) -> None:
        """Raise ValueError for unsupported timeouts without starting work."""
        ...
