# PyInstaller spec for GATE Score Extractor (.exe)
# Build from project root: pyinstaller dist/gateextract.spec --distpath dist --workpath build

import os

block_cipher = None

# Project root is parent of this spec's directory
_project_root = os.path.dirname(os.path.abspath(SPECPATH))
_main_py = os.path.join(_project_root, 'main.py')
_config_yaml = os.path.join(_project_root, 'config.yaml')

a = Analysis(
    [_main_py],
    pathex=[],
    binaries=[],
    datas=[(_config_yaml, '.')],
    hiddenimports=['yaml', 'bs4', 'lxml', 'pdfplumber', 'pypdf'],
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
    name='GateExtract',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
