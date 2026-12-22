"""Resolve project artifact bindings and record evidence for the originals."""

import hashlib
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path


class ArtifactError(ValueError):
    """A required artifact is missing, invalid, or changed."""


@dataclass(frozen=True)
class ArtifactBinding:
    kind: str
    paths: tuple[str, ...] = ()

    @classmethod
    def parse(cls, artifact: str, value: object) -> "ArtifactBinding":
        if isinstance(value, dict):
            if value == {"kind": "revision"}:
                return cls("revision")
            if set(value) == {"kind", "paths"} and value["kind"] == "files":
                paths = value["paths"]
                if isinstance(paths, list) and paths and all(
                    isinstance(path, str) and path.strip() and "\0" not in path for path in paths
                ) and len(set(paths)) == len(paths):
                    return cls("files", tuple(paths))
        raise ArtifactError(f"Artifact {artifact!r} has a missing or invalid binding")

    def resolve(self, root: Path, artifact: str) -> tuple[Path, ...]:
        resolved = []
        for name in self.paths:
            relative = Path(name)
            try:
                if relative.is_absolute() or ".." in relative.parts:
                    raise ValueError("expected a project-relative path without '..'")
                path = (root / relative).resolve()
                parts = path.relative_to(root).parts
                if not parts or parts[0] in {".git", ".harness"}:
                    raise ValueError("artifact path is reserved")
                resolved.append(path)
            except (OSError, RuntimeError, ValueError) as exc:
                raise ArtifactError(f"Artifact {artifact!r}, path {name!r}: {exc}") from exc
        if len(set(resolved)) != len(resolved):
            raise ArtifactError(f"Artifact {artifact!r} has duplicate resolved paths")
        return tuple(resolved)


@dataclass(frozen=True)
class ArtifactEvidence:
    kind: str
    files: dict[str, str] | None = None
    revision: str | None = None

    def reference(self) -> list[str] | str | None:
        return list(self.files) if self.files is not None else self.revision


def capture_files(root: Path, artifact: str, paths: tuple[Path, ...]) -> ArtifactEvidence:
    files = {}
    for path in paths:
        try:
            if not path.is_file():
                raise ValueError("expected an existing file")
            with path.open("rb") as stream:
                files[path.relative_to(root).as_posix()] = hashlib.file_digest(stream, "sha256").hexdigest()
        except (OSError, ValueError) as exc:
            raise ArtifactError(f"Artifact {artifact!r}, path {path}: {exc}") from exc
    return ArtifactEvidence("files", files=files)


class GitRevisions:
    """Read commit evidence from the Git checkout at the exact project root."""

    def __init__(self, root: Path):
        self.root = root

    def _git(self, *arguments: str) -> str:
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        env["GIT_OPTIONAL_LOCKS"] = "0"
        try:
            result = subprocess.run(
                ["git", "-c", "core.fsmonitor=false", *arguments], cwd=self.root, env=env,
                check=True, capture_output=True, text=True, errors="replace", timeout=10,
            )
        except subprocess.CalledProcessError as exc:
            raise ArtifactError(f"Git revision check failed: {exc.stderr.strip()}") from exc
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ArtifactError(f"Git revision check failed: {exc}") from exc
        return result.stdout.removesuffix("\n")

    def _check_root(self) -> None:
        if Path(self._git("rev-parse", "--show-toplevel")).resolve() != self.root:
            raise ArtifactError("Git checkout root does not match the project root")

    def head(self, *, clean: bool = False) -> str:
        self._check_root()
        revision = self._git("rev-parse", "--verify", "HEAD^{commit}")
        if clean and self._git("status", "--porcelain=v1", "--untracked-files=all", "--ignore-submodules=none"):
            raise ArtifactError("The integrated revision requires a clean Git checkout")
        return revision

    def verify(self, revision: str) -> str:
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", revision):
            raise ArtifactError("Expected a full Git commit ID")
        self._check_root()
        if self._git("rev-parse", "--verify", f"{revision}^{{commit}}") != revision:
            raise ArtifactError("The recorded revision does not identify a commit")
        return revision
