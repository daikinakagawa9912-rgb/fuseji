# Fuseji(伏せ字) v0.3.4

生成AIに相談する前に、CSVの**項目名とデータを伏せ字にする**デスクトップアプリです。AIの回答を貼り付けると、元の名前とデータに戻します。データベースへの接続はしません。CSVファイルを登録して使います。

![Fusejiの画面。左にテーブルの一覧、右に元の文、AIに渡す文、AIの回答、元に戻した回答が並ぶ](docs/screenshot.png)

| | 例 |
|---|---|
| 元の文 | `SELECT email FROM customers WHERE customer_name = '見本 太郎'` |
| AIに渡す文 | `SELECT COL_KTX_001 FROM TBL_KTX_001 WHERE COL_KTX_002 = 'VAL_KTX_001'` |

## 特徴

- **CSVを登録して使う**: 1ファイル = 1テーブル。ファイル名がテーブル名、1行目が列名です。DBの接続情報は要りません。
- **どのAIでも使える**: コピー&ペーストで使うので、APIキーは要りません。
- **AIに直接送らない**: 通信しません。対応表はファイルに保存しません。
- **未登録の個人情報も隠す**: メールアドレス、電話番号、12桁以上の番号を形から検出します。
- **取り違えを防ぐ**: トークンに登録ごとの目印(例の `KTX`)が入るので、以前の会話のトークンを別の値に戻すことがありません。

## CSVの形式

- 文字コード: UTF-8（BOMがあっても読み込めます）
- 区切り: カンマ
- 1行目: 見出し（列名）。2行目以降: データ
- ファイル名（拡張子なし）がテーブル名になります。例: `customers.csv` → テーブル `customers`

```csv
customer_id,customer_name,email,amount
1,見本 太郎,taro@example.com,120000
2,試験 花子,hanako@example.com,30000
```

- 列単位で隠すか選べます。最初は文字列の列を隠し、数値・日付の列の値は残します（集計してもらうため）。画面のチェックで変えられます。
- 1列あたり読み込む値（重複なし）は50,000件までです。超えた列は画面に警告が出ます。

サンプルは `samples/customers.csv` と `samples/orders.csv` に入っています。

## 起動

- **exe版**: `Fuseji.exe` をダブルクリックするだけです。Pythonは要りません。ビルド方法は [BUILD_EXE.md](BUILD_EXE.md) を見てください。
- **Python版**: Python 3.11〜3.15が必要です。初回はライブラリのダウンロードがあります。
  - Windows: zipを展開し、`run.bat` をダブルクリック(ライブラリは `%USERPROFILE%\.fuseji` に入ります)
  - macOS / Linux: `./run.sh`

## 使い方

1. 「サンプル」で試すか、「CSVを追加…」でCSVファイルを選びます。複数ファイルも一度に選べます。「CSVを外す」で登録から外せます。
2. 「元の文」に質問やSQLを貼ると、自動で伏せ字にします（貼った直後に「AIに渡す文」が出ます）。ボタンの「伏せ字にする」でも同じことができます。
3. 「AIに渡す文」を目で確認し、コピーしてAIに貼ります。隠し漏れがあれば、元の文でその語を選んで「選択した語も隠す」を押します。
4. AIの回答を「AIの回答」に貼り、「元に戻す」を押します。

AIには「`COL_KTX_001` のような記号は変えずに使ってください」と添えると、戻し漏れが減ります。

アプリを閉じるかCSVを登録し直すと対応表が消え、それまでの回答は元に戻せなくなります。

## 隠せないもの

機密が残らないことを保証するツールではありません。**渡す前に必ず目で確認し、勤務先のデータを扱う場合は社内の規則に従ってください。**

- 値の一部だけ(`LIKE '%見本%'` など)、表記ゆれ(全角と半角、`customerId` と `customer_id`)
- 数値や日付の列の値(初期設定では対象外。「値を隠す」で変更可)
- `date` や `order` などSQLの語と同じ名前と、1文字や3桁以下の数字の値。引用符の中などに限って隠します。
- 読み込みの上限を超えた値(1列50,000種類。画面に警告が出ます)
- 質問文に書いた業務の内容と、表の構造から推測できること

また、コピーした内容はOSのクリップボード履歴に残ることがあります。

## 開発

```sh
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
ruff check .
```

- [設計](docs/DESIGN.md): 構成と、そう決めた理由
- [開発ログ](docs/DEVLOG.md): 作った順番と、途中で見つけた問題
- [exe化の手順](BUILD_EXE.md): Windowsでexeを作る方法

## 変更履歴

- v0.3.4: 利用規約の管轄裁判所を京都地方裁判所・京都簡易裁判所と明記した。
- v0.3.3: 電話番号の列（090-1234-5678 など）が日付と誤判定され、初期設定では隠す対象外になっていた不具合を修正した。電話番号の列は初期設定で隠す対象になった。
- v0.3.2: 「テーブル定義を挿入」を削除した。ボタンの表示を「伏せ字にする」「元に戻す」に変えた。「元の文」に貼り付けると自動で伏せ字にするようにした。
- v0.3.1: exe起動時の ImportError を修正した（PyInstaller が `__main__.py` を親パッケージなしで実行するため、相対インポートが失敗していた）。
- v0.3.0: DB接続をやめ、CSV登録型にした。exe化の準備（PyInstaller、GitHub Actions）を追加した。
- v0.2.2: Windowsの保護機能で起動できない問題に対処した。
- v0.2.0: DBサーバー（SQL Server / PostgreSQL / MySQL）に対応した。
- v0.1.0: 初版。SQLiteに対応した。

## 今後の候補

- 対応表の暗号化保存(日をまたいだ会話を元に戻す)
- 表記ゆれへの対応

## AIの利用について

企画と方針の選択は作者、設計の詳細、実装、テスト、文書はClaude(Anthropic)が行いました。経緯は[開発ログ](docs/DEVLOG.md)にあります。

## Code signing policy

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).

- Authors / Committers: [daikinakagawa9912-rgb](https://github.com/daikinakagawa9912-rgb)
- Reviewers: [daikinakagawa9912-rgb](https://github.com/daikinakagawa9912-rgb)
- Approvers: [daikinakagawa9912-rgb](https://github.com/daikinakagawa9912-rgb)

プライバシーについて：このプログラムは通信しません。This program will not transfer any information to other networked systems unless specifically requested by the user or the person installing or operating it.
