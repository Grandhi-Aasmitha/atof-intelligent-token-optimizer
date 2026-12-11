# -*- mode: python -*-
from PyInstaller.utils.hooks import collect_submodules, copy_metadata

hiddenimports = []
datas = [
    ("..\\..\\src\\atof\\catalog\\features.json", "atof\\catalog"),
    ("..\\..\\src\\atof\\ui\\browser.html", "atof\\ui"),
    ("..\\..\\src\\atof\\ui\\dashboard.html", "atof\\ui"),
    ("..\\..\\src\\atof\\ui\\browser.js", "atof\\ui"),
]
binaries = []
for package in ("atof", "fastapi", "starlette", "uvicorn", "pydantic"):
    hiddenimports.extend(collect_submodules(package))
for distribution in ("atof-intelligent-token-optimizer", "fastapi", "uvicorn"):
    datas.extend(copy_metadata(distribution))

a = Analysis(
    ["atof_runtime_entry.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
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
