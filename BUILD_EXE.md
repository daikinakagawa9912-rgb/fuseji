# exe化の手順（Windows）

Fuseji 0.3.3 は Python が入っていないPCでも使えるよう、exe化して配布します。
exeのビルドは Windows でのみ行います（Linux/macOSではビルドしません）。

## 方法A: GitHub Actionsで自動ビルド（推奨）

1. このリポジトリをGitHubにプッシュする（タグ `v0.3.3` を付けるとリリースも作られます）。
2. GitHubの「Actions」→「build-exe」が走るのを待つ。
3. 完了したら「Artifacts」から `Fuseji-0.3.3-win.zip` をダウンロードする。
4. 中の `Fuseji.exe` をダブルクリックすれば起動します。Pythonのインストールは不要です。

## 方法B: 手元のWindows PCでビルドする

1. Python 3.11〜3.15 をインストールする（https://www.python.org/downloads/）。
   インストール時に「Add python.exe to PATH」にチェックを入れる。
2. このフォルダでコマンドプロンプトを開き、次を実行する。

```bat
py -3 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install pyinstaller
pyinstaller fuseji.spec
```

3. `dist\Fuseji.exe` ができます。`samples` フォルダも一緒に配布用ZIPに入れます。
4. 動作確認：`Fuseji.exe` をダブルクリックし、「サンプル」を押して伏せ字にする・元に戻すができることを確認する。

## 注意

- 初回起動時にWindowsのSmart App Controlやウイルス対策ソフトが警告を出すことがあります。
  自分でビルドしたexeであることを確認し、許可して進めてください。
- exeは署名していません。配布時はBOOTHの商品説明にその旨を書いてください。
- 対応表（トークンと元の語の対応）はexeでもメモリのみで、ファイルには保存しません。
