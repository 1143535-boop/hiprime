from __future__ import annotations
from .invariants import require as _require

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Generic, Protocol, TypeVar

from .resource_finalizer import ResourceError, ResourceState

T = TypeVar("T")


class FileErrorCode(str, Enum):
    NOT_FOUND = "NOT_FOUND"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    INVALID_MODE = "INVALID_MODE"
    IO_FAILURE = "IO_FAILURE"


@dataclass(frozen=True)
class FileError:
    code: FileErrorCode
    detail: str = ""


@dataclass(frozen=True)
class FileOutcome(Generic[T]):
    value: T | None = None
    error: FileError | None = None

    @property
    def ok(self) -> bool:
        return self.error is None

    @classmethod
    def success(cls, value: T) -> "FileOutcome[T]":
        return cls(value=value)

    @classmethod
    def failure(cls, code: FileErrorCode, detail: str = "") -> "FileOutcome[T]":
        return cls(error=FileError(code, detail))


@dataclass(frozen=True)
class IOAuthority:
    capabilities: frozenset[str]
    effects: frozenset[str]

    def validate_file_io(self) -> None:
        if "filesystem" not in self.capabilities:
            raise ResourceError("MISSING_FILESYSTEM_CAPABILITY")
        if "io" not in self.effects:
            raise ResourceError("MISSING_IO_EFFECT")
        if "throw:FileError" not in self.effects and "throw:*" not in self.effects:
            raise ResourceError("MISSING_FILE_ERROR_EFFECT")


class BackendFile(Protocol):
    mode: str
    def read_all(self) -> FileOutcome[bytes]: ...
    def write_all(self, data: bytes) -> FileOutcome[int]: ...
    def close(self) -> None: ...


class FileBackend(Protocol):
    def open_read(self, path: str) -> FileOutcome[BackendFile]: ...
    def open_write(self, path: str) -> FileOutcome[BackendFile]: ...


@dataclass
class _MemHandle:
    fs: "MemoryFileSystem"
    path: str
    mode: str
    closed: bool = False

    def read_all(self) -> FileOutcome[bytes]:
        if self.closed:
            return FileOutcome.failure(FileErrorCode.IO_FAILURE, "backend handle closed")
        if self.mode != "read":
            return FileOutcome.failure(FileErrorCode.INVALID_MODE)
        return FileOutcome.success(self.fs.files[self.path])

    def write_all(self, data: bytes) -> FileOutcome[int]:
        if self.closed:
            return FileOutcome.failure(FileErrorCode.IO_FAILURE, "backend handle closed")
        if self.mode != "write":
            return FileOutcome.failure(FileErrorCode.INVALID_MODE)
        self.fs.files[self.path] = bytes(data)
        return FileOutcome.success(len(data))

    def close(self) -> None:
        self.closed = True


@dataclass
class MemoryFileSystem:
    files: dict[str, bytes] = field(default_factory=dict)
    denied: set[str] = field(default_factory=set)

    def open_read(self, path: str) -> FileOutcome[BackendFile]:
        if path in self.denied:
            return FileOutcome.failure(FileErrorCode.PERMISSION_DENIED)
        if path not in self.files:
            return FileOutcome.failure(FileErrorCode.NOT_FOUND)
        return FileOutcome.success(_MemHandle(self, path, "read"))

    def open_write(self, path: str) -> FileOutcome[BackendFile]:
        if path in self.denied:
            return FileOutcome.failure(FileErrorCode.PERMISSION_DENIED)
        self.files[path] = b""
        return FileOutcome.success(_MemHandle(self, path, "write"))


@dataclass
class _OSHandle:
    fp: object
    mode: str

    def read_all(self) -> FileOutcome[bytes]:
        if self.mode != "read":
            return FileOutcome.failure(FileErrorCode.INVALID_MODE)
        try:
            return FileOutcome.success(self.fp.read())  # type: ignore[attr-defined]
        except OSError as exc:
            return FileOutcome.failure(FileErrorCode.IO_FAILURE, exc.__class__.__name__)

    def write_all(self, data: bytes) -> FileOutcome[int]:
        if self.mode != "write":
            return FileOutcome.failure(FileErrorCode.INVALID_MODE)
        try:
            n = self.fp.write(data)  # type: ignore[attr-defined]
            self.fp.flush()  # type: ignore[attr-defined]
            return FileOutcome.success(int(n))
        except OSError as exc:
            return FileOutcome.failure(FileErrorCode.IO_FAILURE, exc.__class__.__name__)

    def close(self) -> None:
        self.fp.close()  # type: ignore[attr-defined]


@dataclass(frozen=True)
class OSFileSystem:
    root: Path

    def _path(self, path: str) -> Path:
        # R1 adapter deliberately confines the reference test to one temp root.
        p = (self.root / path).resolve()
        root = self.root.resolve()
        if p != root and root not in p.parents:
            raise ResourceError("PATH_OUTSIDE_REFERENCE_ROOT")
        return p

    def open_read(self, path: str) -> FileOutcome[BackendFile]:
        p = self._path(path)
        try:
            return FileOutcome.success(_OSHandle(p.open("rb"), "read"))
        except FileNotFoundError:
            return FileOutcome.failure(FileErrorCode.NOT_FOUND)
        except PermissionError:
            return FileOutcome.failure(FileErrorCode.PERMISSION_DENIED)
        except OSError as exc:
            return FileOutcome.failure(FileErrorCode.IO_FAILURE, exc.__class__.__name__)

    def open_write(self, path: str) -> FileOutcome[BackendFile]:
        p = self._path(path)
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            return FileOutcome.success(_OSHandle(p.open("wb"), "write"))
        except PermissionError:
            return FileOutcome.failure(FileErrorCode.PERMISSION_DENIED)
        except OSError as exc:
            return FileOutcome.failure(FileErrorCode.IO_FAILURE, exc.__class__.__name__)


@dataclass
class OwnedFile:
    backend_handle: BackendFile
    logical_path: str
    state: ResourceState = ResourceState.LIVE
    finalizations: int = 0

    def _require_live(self) -> None:
        if self.state is ResourceState.MOVED:
            raise ResourceError("RESOURCE_MOVED")
        if self.state is ResourceState.FINALIZED:
            raise ResourceError("RESOURCE_FINALIZED")

    def read_all(self) -> FileOutcome[bytes]:
        self._require_live()
        return self.backend_handle.read_all()

    def write_all(self, data: bytes) -> FileOutcome[int]:
        self._require_live()
        return self.backend_handle.write_all(data)

    def move(self) -> "OwnedFile":
        self._require_live()
        self.state = ResourceState.MOVED
        return OwnedFile(self.backend_handle, self.logical_path)

    def finalize(self) -> None:
        self._require_live()
        self.backend_handle.close()
        self.state = ResourceState.FINALIZED
        self.finalizations += 1


@dataclass
class FileRuntime:
    backend: FileBackend

    def open_read(self, authority: IOAuthority, path: str) -> FileOutcome[OwnedFile]:
        authority.validate_file_io()
        out = self.backend.open_read(path)
        if not out.ok:
            return FileOutcome(error=out.error)
        _require((out.value is not None))
        return FileOutcome.success(OwnedFile(out.value, path))

    def open_write(self, authority: IOAuthority, path: str) -> FileOutcome[OwnedFile]:
        authority.validate_file_io()
        out = self.backend.open_write(path)
        if not out.ok:
            return FileOutcome(error=out.error)
        _require((out.value is not None))
        return FileOutcome.success(OwnedFile(out.value, path))
