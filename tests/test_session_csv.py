"""CSV版 Session のテスト。DB版 test_session.py の置き換え。"""

import pytest

from fuseji.csv_source import CsvDatabase
from fuseji.database import schema_text
from fuseji.sample import SAMPLE_QUESTION, create_sample_csvs
from fuseji.session import Session


@pytest.fixture
def session(tmp_path):
    paths = create_sample_csvs(tmp_path)
    database = CsvDatabase(paths)
    yield Session(database)
    database.close()


def test_sample_question_roundtrip(session):
    hidden = session.tokenize(SAMPLE_QUESTION).text
    for secret in ("customer", "order", "email", "amount", "見本", "taro"):
        assert secret not in hidden
    assert session.restore(hidden).text == SAMPLE_QUESTION


def test_schema_roundtrip_hides_every_name(session):
    schema = schema_text(session.database)
    hidden = session.tokenize(schema).text
    for table in session.database.tables:
        for name in [table.name, *(c.name for c in table.columns)]:
            assert f'"{name}"' not in hidden
    assert "CREATE TABLE" in hidden
    assert session.restore(hidden).text == schema


def test_every_text_value_is_hidden(session):
    for table, column in session.value_columns:
        for value in session.database.read_values(table, [column])[column].values:
            assert value not in session.tokenize(f"'{value}'").text


def test_settings(session):
    # 文字列列の値を外すと隠れなくなる
    session.set_values_hidden("customers", "customer_name", False)
    assert session.tokenize("見本 太郎").text == "見本 太郎"
    session.set_values_hidden("customers", "customer_name", True)
    assert "見本" not in session.tokenize("見本 太郎").text
    # 数値列は初期設定では対象外。チェックすると隠れる
    assert session.tokenize("120000").replaced == 0
    session.set_values_hidden("customers", "amount", True)
    assert session.tokenize("120000").replaced == 1
    session.set_name_hidden("customer_name", False)
    session.set_name_hidden("CUSTOMERS", False)
    assert session.tokenize("customers").text == "customers"
    session.add_manual_word("見本")
    assert "見本" not in session.tokenize("LIKE '見本%'").text


def test_tokens_stay_the_same_after_settings_change(session):
    before = session.tokenize("email").text
    session.add_manual_word("x")
    assert session.tokenize("email").text == before


def test_truncation_is_reported(session, tmp_path):
    loaded = session.database.read_values("customers", ["email"])["email"]
    assert not loaded.truncated
    session._values["customers", "email"] = loaded
    assert session.truncated_columns == []


def test_amount_is_not_hidden_by_default_but_name_is(session):
    assert session.tokenize("amount").replaced == 1  # 列名は隠す
    assert session.tokenize("120000").replaced == 0  # 値は初期設定では残す
