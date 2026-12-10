"""CSV読み込みのテスト。1ファイル = 1テーブル。"""

import pytest

from fuseji.csv_source import CsvDatabase, _infer_columns, _looks_date
from fuseji.sample import SAMPLE_CSVS, create_sample_csvs


@pytest.fixture
def csv_dir(tmp_path):
    return create_sample_csvs(tmp_path)


def test_table_name_is_filename_and_header_is_columns(csv_dir):
    db = CsvDatabase(csv_dir)
    assert [t.name for t in db.tables] == ["customers", "orders"]
    customers = db.tables[0]
    assert [c.name for c in customers.columns] == [
        "customer_id", "customer_name", "email", "amount",
    ]
    assert db.dialect_name == "CSV"
    assert db.label == "customers.csv, orders.csv"


def test_string_columns_are_hidden_by_default_and_numbers_are_not(csv_dir):
    db = CsvDatabase(csv_dir)
    customers = db.tables[0]
    by_name = {c.name: c.is_text for c in customers.columns}
    assert by_name == {
        "customer_id": False, "customer_name": True, "email": True, "amount": False,
    }
    orders = db.tables[1]
    assert {c.name: c.type for c in orders.columns}["date"] == "DATE"
    assert {c.name: c.type for c in orders.columns}["amount"] == "INTEGER"


def test_values_are_read_distinct(csv_dir):
    db = CsvDatabase(csv_dir)
    values = db.read_values("customers", ["customer_id", "customer_name", "email", "amount"])
    assert values["customer_id"].values == ["1", "2", "3"]
    assert values["customer_name"].values == ["見本 太郎", "試験 花子", "Pat O'Sample"]
    assert values["email"].values == [
        "taro@example.com", "hanako@example.com", "pat@example.com",
    ]
    assert values["amount"].values == ["120000", "30000", "450000"]
    assert not values["customer_name"].truncated


def test_bom_and_blank_lines_are_ignored(tmp_path):
    path = tmp_path / "t.csv"
    path.write_bytes(b"\xef\xbb\xbfname,score\n\nAlice,10\nBob,20\n")
    db = CsvDatabase([path])
    assert [c.name for c in db.tables[0].columns] == ["name", "score"]
    assert db.read_values("t", ["name"])["name"].values == ["Alice", "Bob"]


def test_empty_file_missing_header_and_duplicate_columns_raise(tmp_path):
    empty = tmp_path / "empty.csv"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="空"):
        CsvDatabase([empty])
    no_header = tmp_path / "noheader.csv"
    no_header.write_text("\n\n", encoding="utf-8")
    with pytest.raises(ValueError):
        CsvDatabase([no_header])
    dup_col = tmp_path / "dup.csv"
    dup_col.write_text("a,a\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="重複"):
        CsvDatabase([dup_col])


def test_duplicate_table_names_and_non_csv_raise(tmp_path):
    a = tmp_path / "a" / "same.csv"
    b = tmp_path / "b" / "same.csv"
    a.parent.mkdir()
    b.parent.mkdir()
    a.write_text("x\n1\n", encoding="utf-8")
    b.write_text("x\n2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="同じテーブル名"):
        CsvDatabase([a, b])
    txt = tmp_path / "note.txt"
    txt.write_text("x\n1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="CSVファイルではありません"):
        CsvDatabase([txt])
    with pytest.raises(ValueError, match="見つかりません"):
        CsvDatabase([tmp_path / "missing.csv"])


def test_non_utf8_raises(tmp_path):
    path = tmp_path / "sjis.csv"
    path.write_bytes("名前\n山田\n".encode("shift_jis"))
    with pytest.raises(ValueError, match="UTF-8"):
        CsvDatabase([path])


def test_truncation_is_reported(tmp_path, monkeypatch):
    import fuseji.csv_source as csv_source

    monkeypatch.setattr(csv_source, "VALUE_LIMIT", 2)
    path = tmp_path / "t.csv"
    path.write_text("name\nA\nB\nC\n", encoding="utf-8")
    db = CsvDatabase([path])
    loaded = db.read_values("t", ["name"])["name"]
    assert loaded.values == ["A", "B"] and loaded.truncated


def test_sample_csv_files_match_code_samples(tmp_path):
    paths = create_sample_csvs(tmp_path)
    assert {p.name for p in paths} == {"customers.csv", "orders.csv"}
    for path in paths:
        assert path.read_text(encoding="utf-8") == SAMPLE_CSVS[path.name]


@pytest.mark.parametrize(
    "value",
    [
        "090-1234-5678",
        "03-1234-5678",
        "080-1111-2222",
        "06-6123-4567",
        "0120-123-456",
        "0123-12-12",  # 形は日付だが年が0始まり
    ],
)
def test_phone_numbers_are_not_dates(value: str) -> None:
    assert not _looks_date(value)


@pytest.mark.parametrize(
    "value",
    [
        "2026-01-15",
        "2026/01/15",
        "2026-12-31",
        "2026/1/5",  # ゼロ埋めなし
        "2024-02-29",  # うるう日
        " 2026-01-15 ",  # 前後の空白
    ],
)
def test_real_dates_are_dates(value: str) -> None:
    assert _looks_date(value)


@pytest.mark.parametrize(
    "value",
    [
        "2026-13-01",  # 13月
        "2026-02-30",  # 存在しない日
        "2023-02-29",  # うるう年でない
        "2026-01/15",  # 区切り文字が混在
        "26-01-15",  # 年が2桁
        "20260115",  # 区切りなし
        "2026-01",
        "",
    ],
)
def test_malformed_dates_are_not_dates(value: str) -> None:
    assert not _looks_date(value)


def test_phone_column_is_not_inferred_as_date() -> None:
    columns = _infer_columns(
        ["氏名", "電話番号"],
        [["山田", "090-1234-5678"], ["佐藤", "03-1234-5678"]],
    )
    assert columns[1].type == "TEXT"
    assert columns[1].is_text
