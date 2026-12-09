"""登録元（CSV）の共通の形と、AIに構造を伝えるための簡易DDL。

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


def schema_text(database: Database, only: set[str] | None = None) -> str:
    """AIに構造を伝えるための簡易DDL。既定値やコメントは機密を含みうるので入れない。"""
    left, right = database.quotes

    def q(name: str) -> str:
        return left + name.replace(right, right * 2) + right

    statements = [f"-- {database.dialect_name}"]
    for table in database.tables:
        if only and table.name not in only:
            continue
        lines = [f"  {q(c.name)} {c.type}".rstrip() for c in table.columns]
        for source, target, target_column in table.foreign_keys:
            reference = f" ({q(target_column)})" if target_column else ""
            lines.append(f"  FOREIGN KEY ({q(source)}) REFERENCES {q(target)}{reference}")
        statements.append(f"CREATE TABLE {q(table.name)} (\n" + ",\n".join(lines) + "\n);")
    return "\n\n".join(statements)
