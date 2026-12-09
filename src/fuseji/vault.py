"""トークンと元の文字列の対応表。メモリ上にだけ置き、ディスクには書かない。"""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass, field

# 母音を除き、意味のある単語ができないようにする
_TAG_LETTERS = "BCDFGHJKMNPQRSTVWXZ"

# 例: COL_KTX_001。AIは小文字にしたり、Markdown用に "\_" と書いたりするので許容する。
# COL_KTX_001_total のような派生名の中でも見つけられるよう "_" は境界とみなす。
TOKEN_RE = re.compile(
    rf"(?<![A-Za-z0-9])(TBL|COL|OBJ|VAL)\\?_([{_TAG_LETTERS}]{{3}})\\?_([0-9]{{3,}})(?![0-9])",
    re.IGNORECASE,
)


def normalize_token(match: re.Match[str]) -> str:
    return "_".join(match.groups()).upper()


@dataclass
class RestoreResult:
    text: str
    restored: int = 0
    unknown: list[str] = field(default_factory=list)


class Vault:
    """1回の接続に1つ作る。tag により、別セッションのトークンを誤って復元しない。"""

    def __init__(self, tag: str | None = None) -> None:
        self.tag = tag or "".join(secrets.choice(_TAG_LETTERS) for _ in range(3))
        self._by_token: dict[str, str] = {}
        self._by_key: dict[tuple[str, str], str] = {}
        self._counts: dict[str, int] = {}

    def issue(self, kind: str, original: str) -> str:
        """original に対応するトークンを返す。未発行なら新しく発行する。"""
        key = (kind, original)
        if key not in self._by_key:
            number = self._counts.get(kind, 0) + 1
            self._counts[kind] = number
            token = f"{kind}_{self.tag}_{number:03d}"
            self._by_key[key] = token
            self._by_token[token] = original
        return self._by_key[key]

    def knows(self, token: str) -> bool:
        return token in self._by_token

    def restore(self, text: str) -> RestoreResult:
        result = RestoreResult("")

        def replace(match: re.Match[str]) -> str:
            token = normalize_token(match)
            if token in self._by_token:
                result.restored += 1
                return self._by_token[token]
            if token not in result.unknown:
                result.unknown.append(token)
            return match.group()

        result.text = TOKEN_RE.sub(replace, text)
        return result
