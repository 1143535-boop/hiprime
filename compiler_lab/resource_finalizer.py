from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import List

class ResourceError(RuntimeError):
    pass

class ResourceState(str, Enum):
    LIVE = "LIVE"
    MOVED = "MOVED"
    FINALIZED = "FINALIZED"

@dataclass
class FinalizerLog:
    events: List[str] = field(default_factory=list)

    def emit(self, event: str) -> None:
        self.events.append(event)

@dataclass
class OwnedResource:
    resource_id: str
    log: FinalizerLog
    state: ResourceState = ResourceState.LIVE

    def _require_live(self) -> None:
        if self.state is ResourceState.MOVED:
            raise ResourceError("RESOURCE_MOVED")
        if self.state is ResourceState.FINALIZED:
            raise ResourceError("RESOURCE_FINALIZED")

    def use(self) -> str:
        self._require_live()
        self.log.emit(f"use:{self.resource_id}")
        return self.resource_id

    def move(self) -> "OwnedResource":
        self._require_live()
        self.state = ResourceState.MOVED
        self.log.emit(f"move:{self.resource_id}")
        return OwnedResource(self.resource_id, self.log, ResourceState.LIVE)

    def finalize(self) -> None:
        self._require_live()
        self.state = ResourceState.FINALIZED
        self.log.emit(f"finalize:{self.resource_id}")

@dataclass
class ResourceScope:
    log: FinalizerLog = field(default_factory=FinalizerLog)
    _owned: List[OwnedResource] = field(default_factory=list)
    closed: bool = False

    def acquire(self, resource_id: str) -> OwnedResource:
        if self.closed:
            raise ResourceError("SCOPE_CLOSED")
        r = OwnedResource(resource_id, self.log)
        self._owned.append(r)
        self.log.emit(f"acquire:{resource_id}")
        return r

    def transfer_out(self, resource: OwnedResource) -> OwnedResource:
        if self.closed:
            raise ResourceError("SCOPE_CLOSED")
        if resource not in self._owned:
            raise ResourceError("RESOURCE_NOT_OWNED_BY_SCOPE")
        moved = resource.move()
        self._owned.remove(resource)
        return moved

    def adopt(self, resource: OwnedResource) -> None:
        if self.closed:
            raise ResourceError("SCOPE_CLOSED")
        resource._require_live()
        if resource in self._owned:
            raise ResourceError("RESOURCE_ALREADY_OWNED")
        self._owned.append(resource)
        self.log.emit(f"adopt:{resource.resource_id}")

    def exit(self, reason: str = "normal") -> None:
        if self.closed:
            raise ResourceError("SCOPE_ALREADY_CLOSED")
        self.log.emit(f"scope_exit:{reason}")
        for resource in reversed(self._owned):
            if resource.state is ResourceState.LIVE:
                resource.finalize()
        self._owned.clear()
        self.closed = True
