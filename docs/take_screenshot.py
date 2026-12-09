"""README用の画面画像を作る: python docs/take_screenshot.py"""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_SCALE_FACTOR", "1.5")

from fuseji.app import MainWindow, create_app  # noqa: E402

app = create_app()
window = MainWindow()
window.show()
window.open_sample()
window.session.vault.tag = "KTX"  # 画像を毎回同じにする
window.tokenize()


def token(word: str) -> str:
    return window.session.tokenize(word).text


# AIの回答の例(実際のAIの出力ではなく、説明用に書いたもの)
name, amount, customer_id = map(token, ("customer_name", "amount", "customer_id"))
window.answer.setPlainText(
    f"COUNT を足すと注文件数も出せます。\n\n"
    f"SELECT c.{name},\n       SUM(o.{amount}) AS {amount}_total,\n"
    f"       COUNT(*) AS {token('orders')}_count\n"
    f"FROM {token('customers')} c\n"
    f"JOIN {token('orders')} o ON o.{customer_id} = c.{customer_id}\n"
    f"WHERE c.{token('email')} = '{token('taro@example.com')}'\n"
    f"GROUP BY c.{name};"
)
window.restore()
app.processEvents()
window.grab().save(str(Path(__file__).with_name("screenshot.png")))
window.close()
