import unittest
from pathlib import Path

from harness.execution import (
    ExecutionAdapter,
    ExecutionCost,
    ExecutionRequest,
    ExecutionResult,
    ExecutionStatus,
    TokenUsage,
)


class FakeBackend:
    def __init__(self, **metadata):
        self.metadata = metadata

    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        return ExecutionResult(ExecutionStatus.SUCCESS, 0.25, text=request.prompt, **self.metadata)


class ExecutionContractTests(unittest.TestCase):
    def test_backend_independently_reports_optional_metadata(self):
        request = ExecutionRequest("architect", "Review the design.", Path.cwd(), 5)
        metadata = {
            "session_id": "test-session",
            "actual_model": "test/model",
            "token_usage": TokenUsage(input=0, output=3),
            "cost": ExecutionCost(0, "USD"),
        }
        for field in (None, *metadata):
            with self.subTest(field=field):
                reported = {field: metadata[field]} if field is not None else {}
                backend: ExecutionAdapter = FakeBackend(**reported)
                result = backend.execute(request)
                self.assertIs(result.status, ExecutionStatus.SUCCESS)
                self.assertEqual(result.duration_seconds, 0.25)
                self.assertEqual(result.text, request.prompt)
                for name in metadata:
                    self.assertEqual(getattr(result, name), reported.get(name))
