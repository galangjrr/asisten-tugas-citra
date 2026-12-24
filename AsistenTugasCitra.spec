# -*- mode: python ; coding: utf-8 -*-
import os
import sys
from PyInstaller.utils.hooks import collect_submodules

ROOT_DIR = os.path.abspath(os.path.join(SPECPATH, '..')) if os.path.basename(SPECPATH).lower() == 'build' else os.path.abspath(SPECPATH)

hiddenimports = []
hiddenimports += collect_submodules('api')
hiddenimports += collect_submodules('agents')
hiddenimports += collect_submodules('exporters')
hiddenimports += collect_submodules('tools')
# Hanya kode SDK. claude.exe tidak ikut, lokasinya diisi pemilik laptop lewat ATC_CLAUDE_CLI, lihat tools/claude_writer.py
hiddenimports += collect_submodules('claude_agent_sdk')

icon_file = os.path.join(ROOT_DIR, 'assets', 'icon.ico')
if not os.path.exists(icon_file):
    icon_file = os.path.join(ROOT_DIR, 'app.ico')

datas = [
    (os.path.join(ROOT_DIR, 'static'), 'static'),
    (os.path.join(ROOT_DIR, 'data'), 'data'),
    (os.path.join(ROOT_DIR, 'assets'), 'assets'),
    (os.path.join(ROOT_DIR, 'saved_modules'), 'saved_modules'),
]

a = Analysis(
    [os.path.join(ROOT_DIR, 'run_app.py')],
    pathex=[ROOT_DIR],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['webview'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

# Onedir, bukan onefile: backend tidak perlu dibongkar ke Temp tiap kali dibuka, jadi startup cepat.
# Hasilnya dist/AsistenTugasCitraServer/ yang dibundel electron-builder lewat desktop/package.json.
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='AsistenTugasCitraServer',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_file,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='AsistenTugasCitraServer',
)
