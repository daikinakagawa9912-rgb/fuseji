"""文章やSQLの中から、登録済みの名前・値と、個人情報らしい文字列を探して置き換える。"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass

from .vault import TOKEN_RE, Vault, normalize_token

# DBに未登録でも隠すもの。メール、電話番号、12桁以上の番号(カード・マイナンバー等)。
PII_RE = re.compile(
    r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+"
    r"|(?<![0-9A-Za-z_-])0[0-9]{1,4}-[0-9]{1,4}-[0-9]{3,4}(?![0-9A-Za-z_-])"
    r"|(?<![0-9A-Za-z_-])0[5789]0[0-9]{8}(?![0-9A-Za-z_-])"
    r"|(?<![0-9A-Za-z_-])\+[0-9]{1,3}(?:[- ]?[0-9]{1,4}){2,4}(?![0-9A-Za-z_-])"
    r"|(?<![0-9A-Za-z_-])[0-9](?:[ -]?[0-9]){11,18}(?![0-9A-Za-z_-])"
)

# どこでも置き換えるとSQLが壊れる語。これらは引用符の中などに限って置き換える。
SQL_WORDS = frozenset(
    """
    add all alter and any as asc avg begin between bigint blob boolean by cascade case cast char
    check coalesce collate column commit concat constraint count create cross current database date
    datetime day decimal default delete desc distinct double drop else end escape except exists
    explain extract false fetch first float for foreign from full group having hour if in index
    inner insert int integer intersect into is join json key last left length like limit lower max
    min minute month natural not null numeric offset on or order outer over partition primary
    rank real references replace returning right rollback round row rows second select set sql
    substr substring sum table temp text then time timestamp to transaction trigger trim true union
    unique update upper user using values varchar view when where window with year
    """.split()
)

# 列名 number があっても ROW_NUMBER の一部を置き換えないための除外リスト
SQL_COMPOUNDS = frozenset(
    """
    array_agg auto_increment char_length column_name current_date current_time current_timestamp
    current_user date_add date_format date_part date_sub date_trunc dense_rank first_value
    group_concat information_schema json_extract json_object json_value last_value nth_value
    octet_length percent_rank row_number session_user sqlite_master string_agg table_name
    time_format to_char to_date to_number to_timestamp
    """.split()
)
_WORD_RE = re.compile(r"[A-Za-z0-9_]+")


def _fold(text: str) -> str:
    """文字数を変えずに小文字化する(位置がずれないようにするため)。"""
    return "".join(low if len(low := c.lower()) == 1 else c for c in text)


def _is_word(char: str) -> bool:
    return char == "_" or (char.isascii() and char.isalnum())


@dataclass(frozen=True)
class Term:
    kind: str  # TBL / COL / OBJ / VAL
    text: str
    quoted_only: bool  # 引用符の中などに限って置き換える
    in_compound: bool  # email_total のような複合語の一部でも置き換える


@dataclass
class TokenizeResult:
    text: str
    replaced: int = 0


class Tokenizer:
    def __init__(self, vault: Vault) -> None:
        self.vault = vault
        self._terms: dict[str, Term] = {}
        # 先頭1文字 -> その文字で始まる語の長さ。数万語でも各位置の照合を辞書引きで済ませる。
        self._lengths: dict[str, set[int]] = defaultdict(set)
        self._sorted: dict[str, list[int]] = {}

    def add_name(self, kind: str, name: str) -> None:
        """テーブル名・列名など。大文字小文字の違いは同じトークンにまとめる。"""
        if name.strip():
            quoted_only = len(name) < 2 or name.lower() in SQL_WORDS
            self._add(Term(kind, name, quoted_only, in_compound=not quoted_only))

    def add_value(self, value: str, force: bool = False) -> None:
        """データの値。force は利用者が手で指定した語で、短くても必ず置き換える。"""
        value = value.strip()
        if not value:
            return
        short_number = value.isascii() and value.isdigit() and len(value) < 4
        risky = len(value) < 2 or value.lower() in SQL_WORDS or short_number
        self._add(Term("VAL", value, risky and not force, in_compound=force), override=force)
        if "'" in value:  # SQLの中では O'Brien が 'O''Brien' と書かれる
            self._add(Term("VAL", value.replace("'", "''"), False, False))

    def _add(self, term: Term, override: bool = False) -> None:
        key = _fold(term.text)
        existing = self._terms.get(key)
        if existing is None:
            self._terms[key] = term
            self._lengths[key[0]].add(len(key))
            self._sorted.pop(key[0], None)
        elif override:
            # 種類(列名か値か)は変えず、どこでも置き換える設定にだけ変える
            self._terms[key] = Term(existing.kind, existing.text, False, True)

    def tokenize(self, text: str) -> TokenizeResult:
        folded = _fold(text)
        tokens = {m.start(): m for m in TOKEN_RE.finditer(text)}
        compounds = {
            m.start(): m.end()
            for m in _WORD_RE.finditer(text)
            if m.group().lower() in SQL_COMPOUNDS
        }
        pii = list(PII_RE.finditer(text))
        out: list[str] = []
        replaced = pos = pii_index = 0

        while pos < len(text):
            # 追加質問などで、発行済みトークンを含む文が貼られたらそのまま残す
            if (known := tokens.get(pos)) and self.vault.knows(normalize_token(known)):
                out.append(known.group())
                pos = known.end()
                continue

            while pii_index < len(pii) and pii[pii_index].end() <= pos:
                pii_index += 1
            # 直前の置換が個人情報の途中で終わったときは、残りの部分も隠す
            pii_end = 0
            if pii_index < len(pii) and pii[pii_index].start() <= pos:
                pii_end = pii[pii_index].end()

            term, end = self._match(text, folded, pos)
            if (compound_end := compounds.get(pos, 0)) > max(end, pii_end):
                out.append(text[pos:compound_end])
                pos = compound_end
                continue
            if pii_end > end:
                out.append(self.vault.issue("VAL", text[pos:pii_end]))
                pos = pii_end
            elif term:
                # 値は表記どおりに戻す必要があるので、入力側の表記で発行する
                original = text[pos:end] if term.kind == "VAL" else term.text
                out.append(self.vault.issue(term.kind, original))
                pos = end
            else:
                out.append(text[pos])
                pos += 1
                continue
            replaced += 1
        return TokenizeResult("".join(out), replaced)

    def _match(self, text: str, folded: str, pos: int) -> tuple[Term | None, int]:
        """pos から始まる最長の語を返す。"""
        first = folded[pos]
        if first not in self._lengths:
            return None, pos
        if first not in self._sorted:
            self._sorted[first] = sorted(self._lengths[first], reverse=True)
        for length in self._sorted[first]:
            end = pos + length
            if end > len(text):  # 末尾を越えるスライスは短い語に化けるので照合しない
                continue
            term = self._terms.get(folded[pos:end])
            if term and self._allowed(term, text, pos, end):
                return term, end
        return None, pos

    @staticmethod
    def _allowed(term: Term, text: str, start: int, end: int) -> bool:
        before = text[start - 1] if start else ""
        after = text[end] if end < len(text) else ""
        # 英数字の語は単語単位で一致させる。日本語は単語の区切りがないので部分一致でよい。
        # 複合語の一部も隠す語では "_" を区切りとみなす(email_total の email を隠す)。
        for outside, inside in ((before, text[start]), (after, text[end - 1])):
            if outside and _is_word(outside) and _is_word(inside):
                if not (term.in_compound and outside == "_"):
                    return False
        if not term.quoted_only:
            return True
        if before and (before + after) in ("''", '""', "``", "[]"):
            return True
        return term.kind != "VAL" and before == "."  # t.date のような列参照
