# -*- mode: python -*-
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = collect_submodules("atof")

a = Analysis(
    ["atof_runtime_entry.py"],
    pathex=[],
    binaries=[],
    datas=[
        ("..\\..\\src\\atof\\catalog\\features.json", "atof\\catalog"),
        ("..\\..\\src\\atof\\ui\\dashboard.html", "atof\\ui"),
        ("..\\..\\src\\atof\\ui\\browser.js", "atof\\ui"),
    ],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="ATOF-Runtime",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
)
