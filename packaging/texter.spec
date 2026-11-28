# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Windows and macOS (Intel and Apple Silicon)."""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

root = Path(SPECPATH).resolve().parent
icon_name = "icon.icns" if sys.platform == "darwin" else "icon.ico"
icon = root / "assets" / icon_name

datas = []
binaries = []
hiddenimports = [
    "texter",
    "texter.ui",
    "texter.engine",
    "texter.audio",
    "texter.formatting",
    "texter.save",
    "texter.paths",
    "texter.languages",
    "texter.models",
    "texter.macos_launch",
    "texter.windows_launch",
]

for package in (
    "customtkinter",
    "tkinterdnd2",
    "faster_whisper",
    "ctranslate2",
    "av",
    "imageio_ffmpeg",
    "huggingface_hub",
    "tokenizers",
    "onnxruntime",
    "tqdm",
):
    try:
        package_datas, package_binaries, package_hidden = collect_all(package)
    except Exception:
        continue
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hidden

model_dat = root / "build" / "medium.dat"
if not model_dat.is_file() or model_dat.stat().st_size < 1_500_000_000:
    raise SystemExit("Нет build/medium.dat. Сначала запустите python packaging/pack_model.py")
datas.append((str(model_dat), "."))

assets = root / "assets"
if assets.exists():
    for asset in assets.iterdir():
        if asset.is_file():
            datas.append((str(asset), "assets"))

a = Analysis(
    [str(root / "run.py")],
    pathex=[str(root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[str(root / "packaging" / "rthook_macos_tk.py")],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Texter",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=sys.platform == "darwin",
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(icon) if icon.exists() else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Texter",
)
if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="TEXTER Studio Pro.app",
        icon=str(icon) if icon.exists() else None,
        bundle_identifier="ru.borisyudin.texter",
        info_plist={
            "CFBundleName": "TEXTER Studio Pro",
            "CFBundleDisplayName": "TEXTER Studio Pro",
            "CFBundleShortVersionString": "1.0.5",
            "CFBundleVersion": "1.0.5",
            "NSHighResolutionCapable": True,
        },
    )
