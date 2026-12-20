from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from typing import Any, Generic, TypeVar

from .dynamic_collections import SliceValue, VecValue

T = TypeVar('T')

class IteratorError(RuntimeError): pass
class IteratorReleased(IteratorError): pass

class IteratorState(str, Enum):
    ACTIVE = 'ACTIVE'
    EXHAUSTED = 'EXHAUSTED'
    RELEASED = 'RELEASED'

@dataclass(frozen=True)
class NextValue(Generic[T]):
    is_some: bool
    value: T | None = None

    @classmethod
    def some(cls, value: T) -> 'NextValue[T]':
        return cls(True, value)

    @classmethod
    def none(cls) -> 'NextValue[T]':
        return cls(False, None)

@dataclass
class ReadIterator(Generic[T]):
    """Finite PCR2-05A read iterator.

    A Vec-backed iterator owns exactly one shared read borrow. `next()` returns
    Option-like NextValue. The first exhausted `next()` releases that borrow;
    repeated `next()` remains `none`. Explicit early `release()` invalidates the
    iterator and releases the borrow.
    """
    _view: SliceValue
    _index: int = 0
    state: IteratorState = IteratorState.ACTIVE

    @classmethod
    def from_vec(cls, owner: VecValue) -> 'ReadIterator[Any]':
        return cls(owner.borrow_read())

    def next(self) -> NextValue[T]:
        if self.state is IteratorState.RELEASED:
            raise IteratorReleased('next_after_release')
        if self.state is IteratorState.EXHAUSTED:
            return NextValue.none()
        if self._index >= self._view.length:
            self._view.release()
            self.state = IteratorState.EXHAUSTED
            return NextValue.none()
        value = self._view.get(self._index)
        self._index += 1
        return NextValue.some(value)

    def release(self) -> None:
        if self.state is IteratorState.RELEASED:
            raise IteratorReleased('double_release')
        if self.state is IteratorState.EXHAUSTED:
            # Exhaustion already discharged the borrow. Cleanup after a normal
            # iterator loop is therefore harmless and needs no second law.
            return
        self._view.release()
        self.state = IteratorState.RELEASED

    @property
    def position(self) -> int:
        return self._index

    def snapshot(self) -> dict[str, Any]:
        return {'state': self.state.value, 'position': self._index, 'length': self._view.length}
