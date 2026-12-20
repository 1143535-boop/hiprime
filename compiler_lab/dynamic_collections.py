from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any

class VecError(RuntimeError): pass
class VecMoved(VecError): pass
class VecBounds(VecError): pass
class VecOOM(VecError): pass
class VecDestroyed(VecError): pass
class VecBorrowConflict(VecError): pass
class SliceReleased(VecError): pass
class SliceReadOnly(VecError): pass

@dataclass
class DeterministicAllocator:
    byte_budget: int
    live_bytes: int = 0
    peak_bytes: int = 0
    alloc_count: int = 0
    free_count: int = 0

    def resize(self, old_bytes: int, new_bytes: int) -> None:
        delta = new_bytes - old_bytes
        if delta > 0 and self.live_bytes + delta > self.byte_budget:
            raise VecOOM('out_of_memory')
        self.live_bytes += delta
        self.peak_bytes = max(self.peak_bytes, self.live_bytes)
        if new_bytes > old_bytes:
            self.alloc_count += 1
        elif new_bytes < old_bytes:
            self.free_count += 1

@dataclass
class VecValue:
    allocator: DeterministicAllocator
    elem_size: int = 8
    length: int = 0
    capacity: int = 0
    _data: list[Any] = field(default_factory=list)
    _state: str = 'AVAILABLE'  # AVAILABLE | MOVED | DESTROYED
    _shared_borrows: int = 0
    _mutable_borrow: bool = False
    _epoch: int = 0

    def _check(self) -> None:
        if self._state == 'MOVED': raise VecMoved('use_after_move')
        if self._state == 'DESTROYED': raise VecDestroyed('use_after_destroy')

    def _check_no_borrow(self) -> None:
        if self._shared_borrows or self._mutable_borrow:
            raise VecBorrowConflict('owner_operation_while_borrowed')

    def _check_owner_read(self) -> None:
        self._check()
        if self._mutable_borrow:
            raise VecBorrowConflict('owner_read_during_mut_borrow')

    def _check_owner_write(self) -> None:
        self._check()
        if self._shared_borrows or self._mutable_borrow:
            raise VecBorrowConflict('owner_write_while_borrowed')

    def _grow_for(self, needed: int) -> None:
        self._check()
        self._check_no_borrow()
        if needed <= self.capacity: return
        new_cap = 4 if self.capacity == 0 else self.capacity
        while new_cap < needed:
            new_cap *= 2
        old_bytes = self.capacity * self.elem_size
        new_bytes = new_cap * self.elem_size
        self.allocator.resize(old_bytes, new_bytes)
        self.capacity = new_cap

    def push(self, value: Any) -> None:
        self._check(); self._check_no_borrow()
        self._grow_for(self.length + 1)
        if self.length == len(self._data): self._data.append(value)
        else: self._data[self.length] = value
        self.length += 1

    def pop(self) -> Any:
        self._check(); self._check_no_borrow()
        if self.length == 0: raise VecBounds('pop_empty')
        self.length -= 1
        return self._data[self.length]

    def get(self, index: int) -> Any:
        self._check_owner_read()
        if index < 0 or index >= self.length: raise VecBounds('index_out_of_bounds')
        return self._data[index]

    def set(self, index: int, value: Any) -> None:
        self._check_owner_write()
        if index < 0 or index >= self.length: raise VecBounds('index_out_of_bounds')
        self._data[index] = value

    def take(self) -> 'VecValue':
        self._check(); self._check_no_borrow()
        out = VecValue(self.allocator, self.elem_size, self.length, self.capacity, self._data, 'AVAILABLE')
        self.length = 0; self.capacity = 0; self._data = []; self._state = 'MOVED'
        return out

    def destroy(self) -> None:
        self._check(); self._check_no_borrow()
        if self.capacity:
            self.allocator.resize(self.capacity * self.elem_size, 0)
        self.length = 0; self.capacity = 0; self._data = []; self._state = 'DESTROYED'

    def snapshot(self) -> dict[str, Any]:
        self._check_owner_read()
        return {'len': self.length, 'cap': self.capacity, 'items': list(self._data[:self.length])}

    def borrow_read(self, start: int = 0, length: int | None = None) -> 'SliceValue':
        self._check()
        if self._mutable_borrow:
            raise VecBorrowConflict('shared_borrow_during_mut_borrow')
        if length is None:
            length = self.length - start
        if start < 0 or length < 0 or start + length > self.length:
            raise VecBounds('slice_out_of_bounds')
        self._shared_borrows += 1
        return SliceValue(self, start, length, 'read', self._epoch)

    def borrow_mut(self, start: int = 0, length: int | None = None) -> 'SliceValue':
        self._check()
        if self._shared_borrows or self._mutable_borrow:
            raise VecBorrowConflict('mutable_borrow_requires_exclusive_owner')
        if length is None:
            length = self.length - start
        if start < 0 or length < 0 or start + length > self.length:
            raise VecBounds('slice_out_of_bounds')
        self._mutable_borrow = True
        return SliceValue(self, start, length, 'mut', self._epoch)

@dataclass
class SliceValue:
    owner: VecValue
    start: int
    length: int
    mode: str  # read | mut
    epoch: int
    _released: bool = False

    def _check(self) -> None:
        if self._released:
            raise SliceReleased('use_after_release')
        self.owner._check()
        if self.epoch != self.owner._epoch:
            raise SliceReleased('slice_invalidated')

    def get(self, index: int) -> Any:
        self._check()
        if index < 0 or index >= self.length:
            raise VecBounds('slice_index_out_of_bounds')
        return self.owner._data[self.start + index]

    def set(self, index: int, value: Any) -> None:
        self._check()
        if self.mode != 'mut':
            raise SliceReadOnly('write_through_read_slice')
        if index < 0 or index >= self.length:
            raise VecBounds('slice_index_out_of_bounds')
        self.owner._data[self.start + index] = value

    def release(self) -> None:
        if self._released:
            raise SliceReleased('double_release')
        self._check()
        if self.mode == 'read':
            self.owner._shared_borrows -= 1
        else:
            self.owner._mutable_borrow = False
        self._released = True

    def snapshot(self) -> dict[str, Any]:
        self._check()
        return {'mode': self.mode, 'len': self.length, 'items': [self.get(i) for i in range(self.length)]}
