"""Fusejiの起動口。`python -m fuseji` でも PyInstaller の exe でも動く。"""

try:
    # モジュールとして起動した場合 (python -m fuseji / run.bat / run.sh)
    from .app import main
except ImportError:
    # スクリプトとして起動した場合 (PyInstaller は __main__.py を
    # 親パッケージなしのトップレベルスクリプトとして実行するため、
    # 相対インポートは ImportError になる)
    from fuseji.app import main

if __name__ == "__main__":
    raise SystemExit(main())
