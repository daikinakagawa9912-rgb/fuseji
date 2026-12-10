"""CSV版の画面テスト。PySide6がない環境ではスキップする。"""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QTextCursor  # noqa: E402
from PySide6.QtWidgets import QMessageBox  # noqa: E402

from fuseji.app import HIDE_NAME, HIDE_VALUES, MainWindow, create_app  # noqa: E402
from fuseji.sample import SAMPLE_QUESTION  # noqa: E402


@pytest.fixture
def window():
    create_app()
    w = MainWindow()
    yield w
    w.close()


def test_buttons_are_disabled_until_connected(window):
    assert not window.tokenize_button.isEnabled()
    assert "サンプル" in window.hidden_status.text()


def test_full_flow(window):
    window.open_sample()
    window.tokenize_button.click()
    window.copy_hidden.click()
    sent = QGuiApplication.clipboard().text()
    assert "customer" not in sent and "見本" not in sent
    window.answer.setPlainText(sent + " COL_BBB_001")
    window.restore_button.click()
    assert window.restored.toPlainText() == SAMPLE_QUESTION + " COL_BBB_001"
    assert "COL_BBB_001" in window.restored_status.text()


def test_stale_output_is_cleared(window):
    window.open_sample()
    window.tokenize()
    window.source.insertPlainText("x")
    assert window.hidden.toPlainText() == ""
    assert not window.copy_hidden.isEnabled()


def test_same_column_name_is_toggled_together(window):
    window.open_sample()
    items = window.tree.findItems(
        "customer_id", Qt.MatchFlag.MatchFixedString | Qt.MatchFlag.MatchRecursive
    )
    assert len(items) == 2
    items[0].setCheckState(HIDE_NAME, Qt.CheckState.Unchecked)
    assert items[1].checkState(HIDE_NAME) == Qt.CheckState.Unchecked
    window.source.setPlainText("customer_id")
    window.tokenize()
    assert window.hidden.toPlainText() == "customer_id"


def test_hide_selection(window):
    window.open_sample()
    window.source.setPlainText("社外秘 計画")
    cursor = window.source.textCursor()
    cursor.movePosition(QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.KeepAnchor, 3)
    window.source.setTextCursor(cursor)
    window.hide_selection()
    assert "社外秘" not in window.hidden.toPlainText()


def test_cancel_switch_keeps_session(window, monkeypatch):
    window.open_sample()
    session = window.session
    no = QMessageBox.StandardButton.No
    monkeypatch.setattr(QMessageBox, "question", lambda *args: no)
    window.open_sample()
    assert window.session is session
    session.tokenize("email")


def test_invalid_file_shows_error(window, monkeypatch, tmp_path):
    shown = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: shown.append(args))
    bad = tmp_path / "bad.csv"
    bad.write_text("", encoding="utf-8")
    assert not window.open_csv_files([bad])
    assert shown and window.session is None


def test_table_check_toggles_text_columns(window):
    window.open_sample()
    customers = window.tree.topLevelItem(0)
    assert customers.checkState(HIDE_VALUES) == Qt.CheckState.Checked
    customers.child(1).setCheckState(HIDE_VALUES, Qt.CheckState.Unchecked)
    assert customers.checkState(HIDE_VALUES) == Qt.CheckState.PartiallyChecked
    customers.setCheckState(HIDE_VALUES, Qt.CheckState.Unchecked)
    assert not any(table == "customers" for table, _ in window.session.value_columns)
    customers.setCheckState(HIDE_VALUES, Qt.CheckState.Checked)
    assert ("customers", "customer_name") in window.session.value_columns
    assert ("customers", "amount") not in window.session.value_columns


def test_warns_when_no_values_are_hidden(window):
    window.open_sample()
    for i in range(window.tree.topLevelItemCount()):
        window.tree.topLevelItem(i).setCheckState(HIDE_VALUES, Qt.CheckState.Unchecked)
    window.tokenize()
    assert "CSVの値は隠していません" in window.hidden_status.text()


def test_button_labels(window):
    assert window.tokenize_button.text() == "伏せ字にする"
    assert window.restore_button.text() == "元に戻す"
    assert not hasattr(window, "schema_button")


def test_paste_auto_tokenizes(window):
    window.open_sample()
    window.source.clear()
    QGuiApplication.clipboard().setText("見本 太郎の注文を教えて")
    window.source.paste()
    assert "見本" not in window.hidden.toPlainText()
    assert "伏せ字にしました" in window.hidden_status.text()
    # 入力欄のテキスト自体は書き換わらない
    assert "見本 太郎" in window.source.toPlainText()


def test_paste_without_session_does_nothing(window):
    QGuiApplication.clipboard().setText("見本 太郎の注文を教えて")
    window.source.paste()
    assert "見本 太郎" in window.source.toPlainText()
    assert window.hidden.toPlainText() == ""


def test_remove_csv_clears_session(window, monkeypatch):
    monkeypatch.setattr(
        QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes
    )
    window.open_sample()
    assert window.session is not None
    window.tree.topLevelItem(0).setSelected(True)
    window.tree.topLevelItem(1).setSelected(True)
    window.remove_csv_files()
    assert window.session is None
    assert not window.tokenize_button.isEnabled()
