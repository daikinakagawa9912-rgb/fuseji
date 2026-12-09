import time

import pytest

from fuseji.tokenizer import Tokenizer
from fuseji.vault import Vault


@pytest.fixture
def tok():
    t = Tokenizer(Vault("KTX"))
    for kind, name in [("TBL", "customers"), ("COL", "email"), ("COL", "customer_name"),
                       ("COL", "name"), ("COL", "date"), ("COL", "顧客名"), ("TBL", "顧客")]:
        t.add_name(kind, name)
    for value in ["田中 太郎", "Tanaka", "O'Brien", "F", "on", "12", "4500"]:
        t.add_value(value)
    return t


def roundtrip(t, text):
    return t.vault.restore(t.tokenize(text).text).text


def test_sql_is_hidden_and_restored(tok):
    sql = "SELECT c.email FROM customers c WHERE customer_name = '田中 太郎'"
    hidden = tok.tokenize(sql).text
    assert hidden == "SELECT c.COL_KTX_001 FROM TBL_KTX_001 c WHERE COL_KTX_002 = 'VAL_KTX_001'"
    assert tok.vault.restore(hidden).text == sql


def test_longest_name_wins(tok):
    assert tok.tokenize("顧客名と顧客").text == "COL_KTX_001とTBL_KTX_001"


def test_ascii_names_match_whole_words_only(tok):
    assert tok.tokenize("rename email2 tanaka_x").replaced == 0
    assert tok.tokenize("emailの一覧").text == "COL_KTX_001の一覧"


def test_names_inside_snake_case_are_hidden(tok):
    """復元後の別名(email_total など)を追加質問で貼っても漏れないこと。"""
    text = "SELECT email_total, idx_customers_email, customer_name_2"
    hidden = tok.tokenize(text).text
    assert not any(word in hidden for word in ("email", "customer"))
    assert tok.vault.restore(hidden).text == text


def test_sql_functions_are_not_broken(tok):
    tok.add_name("COL", "number")
    tok.add_name("COL", "value")
    text = "ROW_NUMBER() OVER (), first_value(x), CURRENT_DATE"
    assert tok.tokenize(text).text == text


def test_name_case_is_merged_but_value_case_is_kept(tok):
    assert roundtrip(tok, "EMAIL") == "email"
    assert roundtrip(tok, "tanaka TANAKA Tanaka") == "tanaka TANAKA Tanaka"
    assert "tanaka" not in tok.tokenize("tanaka").text


def test_sql_words_are_replaced_only_when_quoted_or_qualified(tok):
    assert tok.tokenize("JOIN t ON DATE(x) = 12").replaced == 0
    for text in ['"date"', "`date`", "[date]", "t.date", "'on'", "'F'", "'12'"]:
        assert tok.tokenize(text).replaced == 1, text


def test_escaped_quote(tok):
    sql = "WHERE x = 'O''Brien'"
    assert "Brien" not in tok.tokenize(sql).text
    assert roundtrip(tok, sql) == sql


@pytest.mark.parametrize("secret", [
    "new.user@example.co.jp", "090-1234-5678", "09012345678", "03-1234-5678",
    "+81 90-1234-5678", "4111 1111 1111 1111", "123456789012",
])
def test_unregistered_pii_is_hidden(tok, secret):
    text = f"連絡先は{secret}です"
    assert tok.tokenize(text).text == "連絡先はVAL_KTX_001です"
    assert roundtrip(tok, text) == text


def test_dates_and_amounts_are_not_pii(tok):
    text = "2026-12-08 10:30:00 合計 1,234,567 / 20261208"
    assert tok.tokenize(text).text == text


def test_pii_tail_is_hidden_when_a_term_covers_its_head(tok):
    tok.add_value("担当 090")
    assert "1234" not in tok.tokenize("担当 090-1234-5678").text


def test_forced_value(tok):
    tok.add_value("田中", force=True)
    assert "田中" not in tok.tokenize("LIKE '%田中%'").text
    tok.add_value("apollo", force=True)
    assert "apollo" not in tok.tokenize("apollo_users").text
    tok.add_value("12", force=True)
    assert tok.tokenize("x 12").replaced == 1


def test_known_tokens_pass_through(tok):
    hidden = tok.tokenize("email").text
    assert tok.tokenize(f"{hidden} とは?").text == f"{hidden} とは?"


def test_restore_accepts_how_ai_rewrites_tokens(tok):
    tok.tokenize("email")
    for text, expected in [("col_ktx_001", "email"), (r"COL\_KTX\_001", "email"),
                           ("idx_COL_KTX_001", "idx_email"), ("COL_KTX_001_total", "email_total"),
                           ("COL_KTX_001の一覧", "emailの一覧")]:
        assert tok.vault.restore(text).text == expected


def test_unknown_and_other_session_tokens_are_reported_not_restored(tok):
    tok.tokenize("email")
    result = tok.vault.restore("COL_KTX_0010 COL_KTX_999 COL_BBB_001")
    assert result.restored == 0
    assert result.unknown == ["COL_KTX_0010", "COL_KTX_999", "COL_BBB_001"]


def test_more_than_999_tokens():
    vault = Vault("KTX")
    values = [f"値{i}" for i in range(1500)]
    text = " ".join(vault.issue("VAL", v) for v in values)
    assert vault.restore(text).text == " ".join(values)


def test_large_dictionary_is_fast():
    t = Tokenizer(Vault())
    for i in range(50_000):
        t.add_value(f"user{i:05d}")
    text = "SELECT * FROM t WHERE u = 'user04999' " * 500
    start = time.perf_counter()
    assert t.tokenize(text).replaced == 500
    assert time.perf_counter() - start < 2
