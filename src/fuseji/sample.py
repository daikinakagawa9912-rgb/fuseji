"""試用のための架空データ（CSV版）。実在の人物・企業とは関係ない。

1ファイル = 1テーブル。ファイル名がテーブル名、1行目が見出し。
"""

from __future__ import annotations

from pathlib import Path

CUSTOMERS_CSV = """customer_id,customer_name,email,amount
1,見本 太郎,taro@example.com,120000
2,試験 花子,hanako@example.com,30000
3,Pat O'Sample,pat@example.com,450000
"""

ORDERS_CSV = """order_id,customer_id,product_name,amount,date
1,1,極秘プロジェクトX 設計書,120000,2026-04-01
2,1,保守サービス,30000,2026-05-10
3,2,保守サービス,30000,2026-05-12
4,3,試作機 Mk2,450000,2026-06-30
"""

SAMPLE_CSVS = {"customers.csv": CUSTOMERS_CSV, "orders.csv": ORDERS_CSV}

SAMPLE_QUESTION = """\
次のSQLで、見本 太郎 さんの購入合計だけでなく注文件数も出したいです。書き直してください。

SELECT c.customer_name, SUM(o.amount) AS amount_total
FROM customers c
JOIN orders o ON o.customer_id = c.customer_id
WHERE c.email = 'taro@example.com'
GROUP BY c.customer_name;
"""


def create_sample_csvs(directory: Path) -> list[Path]:
    """サンプルCSVをディレクトリに書き出し、ファイル一覧を返す。"""
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, content in SAMPLE_CSVS.items():
        path = directory / name
        path.write_text(content, encoding="utf-8")
        paths.append(path)
    return paths
