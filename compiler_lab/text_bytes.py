from __future__ import annotations
from dataclasses import dataclass


class BytesTextError(RuntimeError):
    pass


class BytesBounds(BytesTextError):
    pass


class InvalidUTF8(BytesTextError):
    pass


class ScalarBounds(BytesTextError):
    pass


@dataclass(frozen=True)
class BytesValue:
    _data: bytes

    @classmethod
    def from_values(cls, values: list[int] | tuple[int, ...]) -> "BytesValue":
        if any((not isinstance(x, int)) or x < 0 or x > 255 for x in values):
            raise ValueError("byte_value_out_of_range")
        return cls(bytes(values))

    @property
    def byte_len(self) -> int:
        return len(self._data)

    def byte_at(self, index: int) -> int:
        if index < 0 or index >= len(self._data):
            raise BytesBounds("byte_index_out_of_bounds")
        return self._data[index]

    def raw(self) -> bytes:
        return self._data


@dataclass(frozen=True)
class TextValue:
    # Canonical storage is validated UTF-8 bytes. Text is never an arbitrary byte bag.
    _utf8: bytes

    @classmethod
    def from_bytes(cls, value: BytesValue) -> "TextValue":
        try:
            value.raw().decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise InvalidUTF8("invalid_utf8") from exc
        return cls(value.raw())

    @classmethod
    def from_str(cls, value: str) -> "TextValue":
        return cls(value.encode("utf-8", errors="strict"))

    @property
    def byte_len(self) -> int:
        return len(self._utf8)

    @property
    def scalar_len(self) -> int:
        return len(self._utf8.decode("utf-8", errors="strict"))

    def scalar_at(self, index: int) -> int:
        if index < 0:
            raise ScalarBounds("scalar_index_out_of_bounds")
        s = self._utf8.decode("utf-8", errors="strict")
        if index >= len(s):
            raise ScalarBounds("scalar_index_out_of_bounds")
        return ord(s[index])

    def to_bytes(self) -> BytesValue:
        return BytesValue(self._utf8)

    def to_str(self) -> str:
        return self._utf8.decode("utf-8", errors="strict")
