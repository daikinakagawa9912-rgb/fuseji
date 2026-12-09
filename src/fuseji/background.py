"""時間のかかる処理を別スレッドで行い、その間は画面の操作を止める。"""

from __future__ import annotations

from collections.abc import Callable
from threading import Event
from typing import Any

from PySide6.QtCore import QEventLoop, QThread
from PySide6.QtWidgets import QProgressDialog, QWidget


class _Worker(QThread):
    def __init__(self, work: Callable[[], Any]) -> None:
        super().__init__()
        self._work = work
        self.result: Any = None
        self.error: Exception | None = None

    def run(self) -> None:
        try:
            self.result = self._work()
        except Exception as error:  # 画面側のスレッドで投げ直す
            self.error = error


def run_in_background(
    window: QWidget, message: str, work: Callable[[], Any], cancel: Event | None = None
) -> Any:
    """work の結果を返す。例外もそのまま投げる。cancel を渡すと「中止」を表示する。"""
    worker = _Worker(work)
    dialog = QProgressDialog(message, "中止" if cancel else "", 0, 0, window)
    dialog.setWindowTitle("Fuseji")
    dialog.setMinimumDuration(400)
    if cancel:
        dialog.canceled.connect(cancel.set)
    else:
        dialog.setCancelButton(None)
    loop = QEventLoop()
    worker.finished.connect(loop.quit)
    window.setEnabled(False)
    try:
        worker.start()
        loop.exec()
        worker.wait()
    finally:
        window.setEnabled(True)
        dialog.reset()
        dialog.deleteLater()
    if worker.error:
        raise worker.error
    return worker.result
