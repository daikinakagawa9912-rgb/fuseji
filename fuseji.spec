# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build for Fuseji 0.3.1 (Windows exe).

Build on Windows only:
    pip install -r requirements.txt
    pip install pyinstaller
    pyinstaller fuseji.spec

The result is dist/Fuseji.exe (one file, no console).
"""

block_cipher = None

a = Analysis(
    ["src/fuseji/__main__.py"],
    pathex=["src"],
    binaries=[],
    datas=[("samples", "samples")],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="Fuseji",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
