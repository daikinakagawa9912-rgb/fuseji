"""登録中のCSVと「何を隠すか」の設定をまとめ、画面から使う操作を提供する。"""

from __future__ import annotations

from collections import defaultdict
from threading import Event

from .database import ColumnValues, Database
from .tokenizer import Tokenizer, TokenizeResult
from .vault import RestoreResult, Vault


class Cancelled(Exception):
    """利用者が値の読み込みを中止した。"""


class Session:
    def __init__(self, database: Database) -> None:
        self.database = database
        self.vault = Vault()
        self.shown_names: set[str] = set()  # 隠さない名前(小文字)
        self.value_columns: set[tuple[str, str]] = set()
        if database.hide_values_by_default:
            self.value_columns = {
                (table.name, column.name)
                for table in database.tables
                for column in table.columns
                if column.is_text
            }
        self.manual_words: list[str] = []
        self._values: dict[tuple[str, str], ColumnValues] = {}
        self._tokenizer: Tokenizer | None = None

    def set_name_hidden(self, name: str, hidden: bool) -> None:
        """文中の id がどの表のものかは判別できないので、同じ名前はまとめて切り替える。"""
        (self.shown_names.discard if hidden else self.shown_names.add)(name.lower())
        self._tokenizer = None

    def set_values_hidden(self, table: str, column: str, hidden: bool) -> None:
        (self.value_columns.add if hidden else self.value_columns.discard)((table, column))
        self._tokenizer = None

    def add_manual_word(self, word: str) -> None:
        self.manual_words.append(word)
        self._tokenizer = None

    @property
    def is_ready(self) -> bool:
        """prepare() が済んでいて、すぐに変換できるか。"""
        return self._tokenizer is not None

    def prepare(self, cancel: Event | None = None) -> None:
        """隠す語の辞書を作る。値の読み込みに時間がかかることがある。"""
        missing: dict[str, list[str]] = defaultdict(list)
        for table, column in sorted(self.value_columns - self._values.keys()):
            missing[table].append(column)
        for table, columns in missing.items():
            if cancel and cancel.is_set():
                raise Cancelled
            for column, values in self.database.read_values(table, columns).items():
                self._values[table, column] = values
        self._tokenizer = self._build()

    def tokenize(self, text: str) -> TokenizeResult:
        if self._tokenizer is None:
            self.prepare()
        return self._tokenizer.tokenize(text)

    def restore(self, text: str) -> RestoreResult:
        return self.vault.restore(text)

    @property
    def truncated_columns(self) -> list[str]:
        """値が多すぎて一部しか登録できなかった列。"""
        return [
            f"{table}.{column}"
            for (table, column), loaded in self._values.items()
            if loaded.truncated and (table, column) in self.value_columns
        ]

    def _build(self) -> Tokenizer:
        tokenizer = Tokenizer(self.vault)
        tables = self.database.tables
        names = [("TBL", t.name) for t in tables]
        names += [("COL", c.name) for t in tables for c in t.columns]
        # 外部キーの参照先は、別のスキーマにあって一覧に出ないことがある
        for _, target, target_column in (fk for t in tables for fk in t.foreign_keys):
            names += [("TBL", target), ("COL", target_column or "")]
        names += [("OBJ", name) for name in self.database.other_names]
        for kind, name in names:
            if name.lower() not in self.shown_names:
                tokenizer.add_name(kind, name)
        for key in sorted(self.value_columns):
            for value in self._values[key].values:
                tokenizer.add_value(value)
        for word in self.manual_words:
            tokenizer.add_value(word, force=True)
        return tokenizer
