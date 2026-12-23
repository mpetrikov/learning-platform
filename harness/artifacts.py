"""Resolve project artifact bindings and record evidence for the originals."""

import hashlib
import os
import re
import subprocess
import tempfile
from collections.abc import Mapping
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4


class ArtifactError(ValueError):
    """A required artifact is missing, invalid, or changed."""


@dataclass(frozen=True)
class ArtifactBinding:
    kind: str
    paths: tuple[str, ...] = ()
    reuse_original: bool = False

    @classmethod
    def parse(cls, artifact: str, value: object) -> "ArtifactBinding":
        if isinstance(value, dict):
            if value == {"kind": "revision"}:
                return cls("revision")
            if value.get("kind") == "files" and set(value) in ({"kind", "paths"}, {"kind", "paths", "reuse_original"}):
                paths = value["paths"]
                reuse = value.get("reuse_original", False)
                if isinstance(paths, list) and paths and all(
                    isinstance(path, str) and path.strip() and "\0" not in path for path in paths
                ) and len(set(paths)) == len(paths) and type(reuse) is bool:
                    return cls("files", tuple(paths), reuse)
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


def require_distinct_files(bindings: Mapping[str, tuple[Path, ...]], *, protected: tuple[Path, ...] = ()) -> None:
    paths: dict[Path, str | None] = {}
    identities: dict[tuple[int, int], str | None] = {}
    for artifact, files in ((None, protected), *bindings.items()):
        for path in files:
            previous = paths.setdefault(path, artifact)
            try:
                info = path.stat()
            except FileNotFoundError:
                pass
            except OSError as exc:
                raise ArtifactError(f"Cannot identify artifact {artifact!r}: {exc}") from exc
            else:
                previous = identities.setdefault((info.st_dev, info.st_ino), previous)
            if artifact != previous:
                raise ArtifactError(f"Artifacts {previous or 'gate inputs'!r} and {artifact!r} share a file")


def publish_file(path: Path, content: bytes) -> None:
    """Publish complete bytes without replacing an existing file."""
    def verify_existing() -> None:
        if path.is_symlink() or not path.is_file():
            raise ArtifactError(f"Publication path {path} is not a regular file")
        with path.open("rb") as existing:
            if existing.read(len(content) + 1) != content:
                raise ArtifactError(f"Publication path {path} already contains different content")

    try:
        if os.path.lexists(path):
            verify_existing()
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        stream = tempfile.NamedTemporaryFile(dir=path.parent, prefix=".harness-", delete=False)
        temporary = Path(stream.name)
        try:
            with stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(temporary, path)
            except FileExistsError:
                verify_existing()
        finally:
            temporary.unlink()
    except OSError as exc:
        raise ArtifactError(f"Cannot publish artifact {path}: {exc}") from exc


def publish_new_file(root: Path, relative: Path, content: bytes) -> None:
    """Publish complete bytes to a fresh path without following directory links."""
    if relative.anchor or not relative.parts or ".." in relative.parts:
        raise ArtifactError("Publication requires a project-relative file path")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        with ExitStack() as directories:
            directory = os.open(root, flags)
            directories.callback(os.close, directory)
            for part in relative.parts[:-1]:
                try:
                    child = os.open(part, flags, dir_fd=directory)
                except FileNotFoundError:
                    try:
                        os.mkdir(part, dir_fd=directory)
                    except FileExistsError:
                        pass
                    child = os.open(part, flags, dir_fd=directory)
                directories.callback(os.close, child)
                directory = child

            temporary = f".harness-{uuid4().hex}"
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
            try:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(content)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.link(temporary, relative.name, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
            finally:
                os.unlink(temporary, dir_fd=directory)
    except OSError as exc:
        raise ArtifactError(f"Cannot publish artifact {relative}: {exc}") from exc


class GitRevisions:
    """Read commit evidence from the Git checkout at the exact project root."""

    def __init__(self, root: Path):
        self.root = root

    def _git(self, *arguments: str) -> str:
        return self._git_bytes(*arguments).decode("utf-8", errors="surrogateescape").removesuffix("\n")

    def _git_bytes(self, *arguments: str) -> bytes:
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        env["GIT_OPTIONAL_LOCKS"] = "0"
        try:
            result = subprocess.run(
                ["git", "--no-replace-objects", "-c", "core.fsmonitor=false", *arguments], cwd=self.root, env=env,
                check=True, capture_output=True, timeout=10,
            )
        except subprocess.CalledProcessError as exc:
            raise ArtifactError(f"Git revision check failed: {exc.stderr.decode(errors='replace').strip()}") from exc
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ArtifactError(f"Git revision check failed: {exc}") from exc
        return result.stdout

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

    def require_ignored(self, relative: Path) -> None:
        try:
            self._git("check-ignore", "--quiet", "--", f"./{relative.as_posix()}")
        except ArtifactError as exc:
            raise ArtifactError(f"Review output {relative} requires an untracked, Git-ignored path") from exc

    def changed_paths(self, baseline: str, candidate: str) -> set[str]:
        try:
            self._git("merge-base", "--is-ancestor", baseline, candidate)
        except ArtifactError as exc:
            raise ArtifactError("The integrated revision must descend from the source baseline") from exc
        paths = self._git("diff", "--no-ext-diff", "--no-renames", "--name-only", "-z", baseline, candidate, "--")
        return set(paths.rstrip("\0").split("\0")) if paths else set()

    def tree_diff(self, baseline: str, candidate: str) -> bytes:
        """Compare verified commits using candidate attributes and fixed patch options."""
        return self._git_bytes(
            f"--attr-source={candidate}", "-c", "core.quotePath=true",
            "-c", "diff.suppressBlankEmpty=false", "diff-tree", "-r", "--no-commit-id",
            "--patch", "--full-index", "--binary", "--no-color", "--no-ext-diff", "--no-textconv",
            "--no-renames", "--diff-algorithm=myers", "--no-indent-heuristic", "--unified=3",
            "--inter-hunk-context=0", "--src-prefix=a/", "--dst-prefix=b/", "--no-relative",
            "--output-indicator-new=+", "--output-indicator-old=-", "--output-indicator-context= ",
            "--ignore-submodules=none", "--submodule=short", "-O/dev/null", baseline, candidate, "--",
        )

    def verify_tree_files(self, revision: str, artifact: str, files: Mapping[str, str]) -> None:
        for path, digest in files.items():
            try:
                content = self._git_bytes("cat-file", "blob", f"{revision}:{path}")
            except ArtifactError as exc:
                raise ArtifactError(f"Candidate lacks committed file {path!r} for {artifact!r}") from exc
            if hashlib.sha256(content).hexdigest() != digest:
                raise ArtifactError(f"Candidate file {path!r} differs from recorded {artifact!r} evidence")
