"""登録元（CSV）の共通の形。

DBへの接続はしない。値の読み込みは各登録元（csv_source.CsvDatabase）が行う。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

VALUE_LIMIT = 50_000  # 1列あたりに読み込む値(重複なし)の上限


@dataclass(frozen=True)
class Column:
    name: str
    type: str
    is_text: bool


@dataclass
class Table:
    name: str
    columns: list[Column]
    foreign_keys: list[tuple[str, str, str | None]] = field(default_factory=list)


@dataclass
class ColumnValues:
    values: list[str]
    truncated: bool


class Database(Protocol):
    """画面と Session から見た登録元。"""

    label: str
    dialect_name: str
    quotes: tuple[str, str]
    hide_values_by_default: bool
    tables: list[Table]
    other_names: list[str]

    def read_values(self, table_name: str, columns: list[str]) -> dict[str, ColumnValues]: ...

    def close(self) -> None: ...
