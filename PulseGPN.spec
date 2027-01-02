# -*- mode: python ; coding: utf-8 -*-

import os

base_dir = os.path.abspath(SPECPATH)
datas = []
storage_db = os.path.join(base_dir, 'storage.db')
if os.path.isfile(storage_db):
    datas.append((storage_db, '.'))

icon_path = os.path.join(base_dir, 'assets', 'pulsegpn.ico')
if os.path.isfile(icon_path):
    datas.append((icon_path, 'assets'))

a = Analysis(
    [os.path.join(base_dir, 'PulseGPN.py')],
    pathex=[base_dir],
    binaries=[],
    datas=datas,
    hiddenimports=[
        'queue',
        'psutil',
        'ctypes',
        'pystray',
        'PIL',
        'PIL._imagingtk',
        'PIL.Image',
        'PIL.ImageDraw',
        'PIL.ImageTk',
        'pulsegpn',
        'pulsegpn.config',
        'pulsegpn.network',
        'pulsegpn.games',
        'pulsegpn.tweaks',
        'pulsegpn.ui_theme',
        'pulsegpn.app',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'numpy',
        'scipy',
        'matplotlib',
        'pandas',
        'pytest',
        'unittest',
        'pydoc',
        'xmlrpc',
        'setuptools',
        'pkg_resources',
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='PulseGPN',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_path if os.path.isfile(icon_path) else None,
    uac_admin=True,
)
