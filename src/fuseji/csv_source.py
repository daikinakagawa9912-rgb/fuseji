"""CSVファイルをテーブルとして読み込む。DBへの接続はしない。

仕様:
- 1ファイル = 1テーブル。ファイル名（拡張子なし）がテーブル名。
- 1行目が見出し（列名）、2行目以降がデータ。
- 文字コードは UTF-8（BOM可）、区切りはカンマ。
- 列の型は値から推測する。空でない値がすべて数値に見える列は数値列、
  それ以外は文字列列とする。文字列列は最初から「値を隠す」対象、
  数値列は対象外（画面で個別に変えられる）。
"""

from __future__ import annotations

import csv
import re
from datetime import date
from pathlib import Path

from .database import VALUE_LIMIT, Column, ColumnValues, Table


def _looks_numeric(value: str) -> bool:
    """整数・小数・マイナス・指数表記の数値に見えるか。"""
    text = value.strip()
    if not text:
        return False
    try:
        float(text.replace(",", ""))
        return True
    except ValueError:
        return False


# 年4桁・月1〜2桁・日1〜2桁で、区切りは "-" か "/" のどちらか一方に揃っていること。
_DATE_RE = re.compile(r"(\d{4})([-/])(\d{1,2})\2(\d{1,2})")


def _looks_date(value: str) -> bool:
    """YYYY-MM-DD や YYYY/MM/DD のような日付に見えるか。

    電話番号（090-1234-5678 など）を日付と取り違えないよう、
    年は4桁かつ0始まりでないこと、区切り文字が揃っていること、
    実在する年月日であることを確かめる。
    """
    text = value.strip()
    match = _DATE_RE.fullmatch(text)
    if match is None:
        return False
    year, month, day = int(match.group(1)), int(match.group(3)), int(match.group(4))
    if year < 1000:  # 0123-12-12 のような0始まりの番号を除く
        return False
    try:
        date(year, month, day)
    except ValueError:  # 2026-13-01 や 2026-02-30 など
        return False
    return True


def _infer_columns(header: list[str], rows: list[list[str]]) -> list[Column]:
    columns: list[Column] = []
    for index, name in enumerate(header):
        values = [row[index] for row in rows if index < len(row) and row[index].strip()]
        if not values:
            # データがない列は文字列として扱い、隠す対象にしておく。
            columns.append(Column(name, "TEXT", True))
            continue
        if all(_looks_date(v) for v in values):
            columns.append(Column(name, "DATE", False))
        elif all(_looks_numeric(v) for v in values):
            is_int = all(v.strip().lstrip("-").isdigit() for v in values)
            columns.append(Column(name, "INTEGER" if is_int else "REAL", False))
        else:
            columns.append(Column(name, "TEXT", True))
    return columns


class CsvDatabase:
    """CSVファイル群を、Session から見たデータベースとして扱う。"""

    dialect_name = "CSV"
    quotes = ('"', '"')
    hide_values_by_default = True

    def __init__(self, paths: list[str | Path]) -> None:
        if not paths:
            raise ValueError("CSVファイルが指定されていません。")
        resolved = [Path(p).resolve() for p in paths]
        for path in resolved:
            if not path.is_file():
                raise ValueError(f"CSVファイルが見つかりません: {path.name}")
            if path.suffix.lower() != ".csv":
                raise ValueError(f"CSVファイルではありません: {path.name}")
        names = [p.stem for p in resolved]
        if len(set(names)) != len(names):
            seen: set[str] = set()
            dup = next(n for n in names if n in seen or seen.add(n) is not None)
            raise ValueError(f"同じテーブル名のCSVがあります: {dup}")
        self.paths: dict[str, Path] = dict(zip(names, resolved, strict=True))
        self.label = ", ".join(p.name for p in resolved)
        self.tables: list[Table] = []
        self.other_names: list[str] = []
        for name, path in self.paths.items():
            header, rows = self._read_rows(path)
            self.tables.append(Table(name, _infer_columns(header, rows)))

    @staticmethod
    def _read_rows(path: Path) -> tuple[list[str], list[list[str]]]:
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as f:
                reader = csv.reader(f)
                rows = [row for row in reader if row and any(c.strip() for c in row)]
        except UnicodeDecodeError as exc:
            raise ValueError(
                f"{path.name} は UTF-8 ではありません。UTF-8 で保存してください。"
            ) from exc
        except OSError as exc:
            raise ValueError(f"{path.name} を開けませんでした: {exc}") from exc
        if not rows:
            raise ValueError(f"{path.name} が空です。1行目に見出しを入れてください。")
        header = [c.strip() for c in rows[0]]
        if not any(header):
            raise ValueError(f"{path.name} の見出しが空です。1行目に列名を入れてください。")
        if len(set(header)) != len(header):
            raise ValueError(f"{path.name} に重複した列名があります。")
        return header, rows[1:]

    def read_values(self, table_name: str, columns: list[str]) -> dict[str, ColumnValues]:
        path = self.paths[table_name]
        header, rows = self._read_rows(path)
        index = {name: i for i, name in enumerate(header)}
        result: dict[str, ColumnValues] = {}
        for column in columns:
            col_index = index[column]
            seen: dict[str, None] = {}
            truncated = False
            for row in rows:
                if col_index >= len(row):
                    continue
                value = row[col_index].strip()
                if not value or value in seen:
                    continue
                if len(seen) >= VALUE_LIMIT:
                    truncated = True
                    break
                seen[value] = None
            result[column] = ColumnValues(list(seen), truncated)
        return result

    def close(self) -> None:
        """CSVは開きっぱなしにしないので、何もしない。"""
