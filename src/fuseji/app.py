"""デスクトップ画面。変換の処理は持たず、Session を呼び出すだけにする。

v0.3.0: DB接続をやめ、CSV登録型にした。1ファイル = 1テーブル。
"""

from __future__ import annotations

import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from threading import Event

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .background import run_in_background
from .csv_source import CsvDatabase
from .database import Database
from .sample import SAMPLE_QUESTION, create_sample_csvs
from .session import Cancelled, Session
from .vault import TOKEN_RE

NAME, HIDE_NAME, HIDE_VALUES = range(3)
KEY_ROLE = Qt.ItemDataRole.UserRole
TEXT_ROLE = Qt.ItemDataRole.UserRole + 1

STYLE = """
QWidget { font-size: 13px; color: #1f2933; }
QMainWindow, QSplitter, QDialog { background: #f3f5f7; }
QPlainTextEdit, QTreeWidget { background: #ffffff; border: 1px solid #cbd2d9; border-radius: 4px; }
QPlainTextEdit { padding: 4px; }
QTreeWidget::item:selected { background: #d9e2ec; color: #1f2933; }
QPlainTextEdit[readOnly="true"] { background: #f9fafb; }
QPushButton { background: #ffffff; border: 1px solid #9aa5b1; border-radius: 4px;
              padding: 6px 12px; }
QPushButton:hover { background: #e4e7eb; }
QPushButton:focus { border-color: #0b6e75; }
QPushButton[primary="true"] { background: #0b6e75; border-color: #0b6e75; color: #ffffff; }
QPushButton[primary="true"]:hover { background: #09565c; }
QPushButton:disabled, QPushButton[primary="true"]:disabled {
    background: #e4e7eb; border-color: #cbd2d9; color: #7b8794; }
QLabel[heading="true"] { font-size: 15px; font-weight: 600; }
QLabel[warning="true"] { color: #a33a00; }
"""


class TokenHighlighter(QSyntaxHighlighter):
    """トークンに色を付け、隠れた箇所と残っている箇所を見分けやすくする。"""

    def __init__(self, document) -> None:
        super().__init__(document)
        self._format = QTextCharFormat()
        self._format.setBackground(QColor("#cdeeee"))
        self._format.setForeground(QColor("#084c52"))

    def highlightBlock(self, text: str) -> None:  # noqa: N802 (Qtの命名)
        # Qtの位置はUTF-16単位なので、絵文字などがあってもずれないように数え直す
        for match in TOKEN_RE.finditer(text):
            start = len(text[: match.start()].encode("utf-16-le")) // 2
            self.setFormat(start, len(match.group()), self._format)


class PasteEditor(QPlainTextEdit):
    """「元の文」用の入力欄。ペーストしたら自動で伏せ字化する。

    Ctrl+V / Shift+Insert も右クリックメニューの「貼り付け」も、
    すべて QPlainTextEdit.paste() を通るので、ここで拾える。
    """

    pasted = Signal()

    def paste(self) -> None:  # noqa: N802 (Qtの命名)
        super().paste()
        self.pasted.emit()


def _heading(text: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("heading", True)
    return label


def _button(text: str, handler, primary: bool = False) -> QPushButton:
    button = QPushButton(text)
    button.setProperty("primary", primary)
    button.clicked.connect(lambda: handler())
    return button


def _editor(placeholder: str, read_only: bool = False) -> QPlainTextEdit:
    editor = QPlainTextEdit()
    editor.setPlaceholderText(placeholder)
    editor.setReadOnly(read_only)
    editor.setTabChangesFocus(True)
    return editor


def _row(*widgets: QWidget) -> QHBoxLayout:
    row = QHBoxLayout()
    for widget in widgets:
        row.addWidget(widget)
    row.addStretch()
    return row


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Fuseji")
        self.resize(1280, 800)
        self.session: Session | None = None
        self._csv_paths: list[Path] = []
        self._sample_dir: tempfile.TemporaryDirectory | None = None
        self._busy = False

        splitter = QSplitter()
        splitter.addWidget(self._build_sidebar())
        splitter.addWidget(self._build_workspace())
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([390, 890])
        self.setCentralWidget(splitter)
        self._set_connected(False)
        self._clear_hidden()
        self._clear_restored()

    # ---- 画面の組み立て ----

    def _build_sidebar(self) -> QWidget:
        self.connection = QLabel("CSVが未登録です")
        self.connection.setWordWrap(True)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["テーブル / 列", "名前を隠す", "値を隠す"])
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(NAME, QHeaderView.ResizeMode.Stretch)
        for column in (HIDE_NAME, HIDE_VALUES):
            self.tree.header().setSectionResizeMode(
                column, QHeaderView.ResizeMode.ResizeToContents
            )
        self.tree.itemChanged.connect(self._on_item_changed)

        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.addWidget(_heading("CSVファイル"))
        layout.addLayout(
            _row(
                _button("CSVを追加…", self.choose_csv_files),
                _button("CSVを外す", self.remove_csv_files),
                _button("サンプル", self.open_sample),
            )
        )
        layout.addWidget(self.connection)
        layout.addWidget(self.tree, 1)
        return panel

    def _build_workspace(self) -> QWidget:
        self.source = PasteEditor()
        self.source.setPlaceholderText("AIに聞きたいこと、SQL、データなどを貼り付け")
        self.source.setTabChangesFocus(True)
        self.source.pasted.connect(self._on_source_pasted)
        self.hidden = _editor("伏せ字にした文がここに出ます", read_only=True)
        self.answer = _editor("AIの回答を貼り付け")
        self.restored = _editor("元の名前とデータに戻した文がここに出ます", read_only=True)
        self._highlighters = [TokenHighlighter(e.document()) for e in (self.hidden, self.answer)]

        self.tokenize_button = _button("伏せ字にする", self.tokenize, primary=True)
        self.word_button = _button("選択した語も隠す", self.hide_selection)
        self.copy_hidden = _button("コピー", lambda: self._copy(self.hidden))
        self.restore_button = _button("元に戻す", self.restore, primary=True)
        self.copy_restored = _button("コピー", lambda: self._copy(self.restored))
        self.hidden_status = QLabel()
        self.restored_status = QLabel()
        for label in (self.hidden_status, self.restored_status):
            label.setWordWrap(True)

        # 変換元を直したあとに、古い変換結果をコピーしてしまうのを防ぐ
        self.source.textChanged.connect(self._clear_hidden)
        self.answer.textChanged.connect(self._clear_restored)

        panel = QWidget()
        grid = QGridLayout(panel)
        grid.addWidget(_heading("1. 元の文"), 0, 0)
        grid.addWidget(_heading("2. AIに渡す文"), 0, 1)
        grid.addWidget(self.source, 1, 0)
        grid.addWidget(self.hidden, 1, 1)
        grid.addLayout(
            _row(self.tokenize_button, self.word_button), 2, 0
        )
        grid.addLayout(_row(self.copy_hidden), 2, 1)
        grid.addWidget(self.hidden_status, 3, 0, 1, 2)
        grid.addWidget(_heading("3. AIの回答"), 4, 0)
        grid.addWidget(_heading("4. 元に戻した回答"), 4, 1)
        grid.addWidget(self.answer, 5, 0)
        grid.addWidget(self.restored, 5, 1)
        grid.addLayout(_row(self.restore_button), 6, 0)
        grid.addLayout(_row(self.copy_restored), 6, 1)
        grid.addWidget(self.restored_status, 7, 0, 1, 2)
        for row in (1, 5):
            grid.setRowStretch(row, 1)
        for column in (0, 1):
            grid.setColumnStretch(column, 1)
        return panel

    # ---- CSV ----

    def choose_csv_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "CSVを追加", "", "CSV (*.csv);;すべてのファイル (*)"
        )
        if paths:
            self.add_csv_files([Path(p) for p in paths])

    def add_csv_files(self, paths: list[Path]) -> bool:
        merged: list[Path] = list(self._csv_paths)
        for path in paths:
            resolved = path.resolve()
            if resolved not in [p.resolve() for p in merged]:
                merged.append(path)
        return self._open_csv_files(merged)

    def remove_csv_files(self) -> None:
        selected = {(i.parent() or i).text(NAME) for i in self.tree.selectedItems()}
        if not selected:
            self._status(self.hidden_status, "左の一覧で外すテーブルを選んでください。", True)
            return
        remaining = [p for p in self._csv_paths if p.stem not in selected]
        if not remaining:
            if self.session and not self._confirm_switch():
                return
            if self.session:
                self.session.database.close()
            self.session = None
            self._csv_paths = []
            self.tree.clear()
            self.connection.setText("CSVが未登録です")
            self._set_connected(False)
            self._clear_hidden()
            self._clear_restored()
            return
        self._open_csv_files(remaining)

    def open_sample(self) -> None:
        directory = tempfile.TemporaryDirectory(prefix="fuseji-", ignore_cleanup_errors=True)
        paths = create_sample_csvs(Path(directory.name))
        if self._open_csv_files(paths):
            self._sample_dir = directory
            self.source.setPlainText(SAMPLE_QUESTION)

    def open_csv_files(self, paths: list[Path]) -> bool:
        return self._open_csv_files(paths)

    def _open_csv_files(self, paths: list[Path]) -> bool:
        if self.session and not self._confirm_switch():
            return False
        try:
            database = self._run("CSVを読み込んでいます…", lambda: CsvDatabase(paths))
        except Exception as error:
            self._error("CSVを開けませんでした", error)
            return False
        if self.session:
            self.session.database.close()
        self.session = Session(database)
        self._csv_paths = list(paths)
        self.connection.setText(f"{database.label}({len(database.tables)}テーブル)")
        self._fill_tree()
        self._set_connected(True)
        self._clear_hidden()
        self._clear_restored()
        return True

    def _open(self, connect: Callable[[], Database]) -> bool:
        if self.session and not self._confirm_switch():
            return False
        try:
            database = self._run("読み込んでいます…", connect)
        except Exception as error:
            self._error("開けませんでした", error)
            return False
        if self.session:
            self.session.database.close()
        self.session = Session(database)
        self.connection.setText(f"{database.label}({len(database.tables)}テーブル)")
        self._fill_tree()
        self._set_connected(True)
        self._clear_hidden()
        self._clear_restored()
        return True

    def _confirm_switch(self) -> bool:
        answer = QMessageBox.question(
            self,
            "登録の切り替え",
            "登録し直すと対応表が消え、これまでのAIの回答は元に戻せなくなります。続けますか?",
        )
        return answer == QMessageBox.StandardButton.Yes

    def _fill_tree(self) -> None:
        self.tree.blockSignals(True)
        self.tree.clear()
        for table in self.session.database.tables:
            parent = QTreeWidgetItem(self.tree, [table.name])
            parent.setCheckState(HIDE_NAME, Qt.CheckState.Checked)
            parent.setToolTip(HIDE_VALUES, "文字列の列をまとめて切り替えます")
            for column in table.columns:
                key = (table.name, column.name)
                item = QTreeWidgetItem(parent, [column.name])
                item.setToolTip(NAME, column.type)
                item.setData(NAME, KEY_ROLE, key)
                item.setData(HIDE_VALUES, TEXT_ROLE, column.is_text)
                item.setCheckState(HIDE_NAME, Qt.CheckState.Checked)
                hidden = key in self.session.value_columns
                item.setCheckState(
                    HIDE_VALUES, Qt.CheckState.Checked if hidden else Qt.CheckState.Unchecked
                )
            self._update_table_check(parent)
        if len(self.session.database.tables) <= 10:
            self.tree.expandAll()
        self.tree.blockSignals(False)

    @staticmethod
    def _text_items(parent: QTreeWidgetItem) -> list[QTreeWidgetItem]:
        children = [parent.child(i) for i in range(parent.childCount())]
        return [c for c in children if c.data(HIDE_VALUES, TEXT_ROLE)]

    def _update_table_check(self, parent: QTreeWidgetItem) -> None:
        states = {c.checkState(HIDE_VALUES) for c in self._text_items(parent)}
        if states:
            mixed = Qt.CheckState.PartiallyChecked
            parent.setCheckState(HIDE_VALUES, states.pop() if len(states) == 1 else mixed)

    def _on_item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        state = item.checkState(column)
        checked = state == Qt.CheckState.Checked
        if column == HIDE_VALUES:
            parent = item.parent()
            self.tree.blockSignals(True)
            for target in [item] if parent else self._text_items(item):
                target.setCheckState(HIDE_VALUES, state)
                self.session.set_values_hidden(*target.data(NAME, KEY_ROLE), checked)
            if parent:
                self._update_table_check(parent)
            self.tree.blockSignals(False)
            self.tree.viewport().update()
        elif column == HIDE_NAME:
            self.session.set_name_hidden(item.text(NAME), checked)
            self.tree.blockSignals(True)
            flags = Qt.MatchFlag.MatchFixedString | Qt.MatchFlag.MatchRecursive
            for same in self.tree.findItems(item.text(NAME), flags, NAME):
                same.setCheckState(HIDE_NAME, state)
            self.tree.blockSignals(False)
            self.tree.viewport().update()
        self._clear_hidden()

    # ---- 変換 ----

    def tokenize(self) -> None:
        session = self.session
        if not session.is_ready:
            cancel = Event()
            try:
                self._run("隠す値を読み込んでいます…", lambda: session.prepare(cancel), cancel)
            except Cancelled:
                return
            except Exception as error:
                self._error("データを読み込めませんでした", error)
                return
        result = session.tokenize(self.source.toPlainText())
        self.hidden.setPlainText(result.text)
        self.copy_hidden.setEnabled(bool(result.text))
        message = (
            f"{result.replaced}か所を伏せ字にしました。"
            "渡す前に、残っている機密がないか確認してください。"
        )
        truncated = session.truncated_columns
        if truncated:
            more = f" ほか{len(truncated) - 3}列" if len(truncated) > 3 else ""
            message += f" 値が多いため一部しか隠せない列: {', '.join(truncated[:3])}{more}"
        if not session.value_columns:
            message += (
                " CSVの値は隠していません。"
                "必要なテーブルの「値を隠す」にチェックしてください。"
            )
        warning = bool(truncated) or not session.value_columns
        self._status(self.hidden_status, message, warning)

    def restore(self) -> None:
        result = self.session.restore(self.answer.toPlainText())
        self.restored.setPlainText(result.text)
        self.copy_restored.setEnabled(bool(result.text))
        message = f"{result.restored}か所を元に戻しました。"
        if result.unknown:
            message += f" 対応表にないため戻せないトークン: {', '.join(result.unknown)}"
        self._status(self.restored_status, message, warning=bool(result.unknown))

    def hide_selection(self) -> None:
        word = self.source.textCursor().selectedText().replace(" ", "\n").strip()
        if not word:
            self._status(self.hidden_status, "「元の文」で隠したい語を選択してください。", True)
            return
        self.session.add_manual_word(word)
        self.tokenize()

    # ---- 補助 ----

    def _on_source_pasted(self) -> None:
        """ペースト直後に自動で伏せ字化する。CSV未登録なら何もしない。"""
        if self.session is None or not self.source.toPlainText().strip():
            return
        self.tokenize()

    def _run(self, message: str, work: Callable, cancel: Event | None = None):
        self._busy = True
        try:
            return run_in_background(self, message, work, cancel)
        finally:
            self._busy = False

    def _set_connected(self, connected: bool) -> None:
        for button in (
            self.tokenize_button, self.word_button, self.restore_button,
        ):  # fmt: skip
            button.setEnabled(connected)

    def _clear_hidden(self) -> None:
        self.hidden.clear()
        self.copy_hidden.setEnabled(False)
        hint = "左の「サンプル」で試すか、CSVを追加して始めてください。"
        self._status(self.hidden_status, "" if self.session else hint)

    def _clear_restored(self) -> None:
        self.restored.clear()
        self.copy_restored.setEnabled(False)
        self._status(self.restored_status, "")

    @staticmethod
    def _copy(editor: QPlainTextEdit) -> None:
        QGuiApplication.clipboard().setText(editor.toPlainText())

    @staticmethod
    def _status(label: QLabel, text: str, warning: bool = False) -> None:
        label.setText(text)
        label.setProperty("warning", warning)
        label.style().polish(label)

    def _error(self, title: str, error: Exception) -> None:
        QMessageBox.warning(self, title, f"{title}。\n\n{error}")

    def closeEvent(self, event) -> None:  # noqa: N802 (Qtの命名)
        if self._busy:  # 読み込み中に閉じると、別スレッドの処理が残って異常終了する
            event.ignore()
            return
        if self.session:
            self.session.database.close()
        if self._sample_dir:
            self._sample_dir.cleanup()
        super().closeEvent(event)


def create_app() -> QApplication:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setStyleSheet(STYLE)
    return app


def main() -> int:
    app = create_app()
    window = MainWindow()
    window.show()
    return app.exec()
