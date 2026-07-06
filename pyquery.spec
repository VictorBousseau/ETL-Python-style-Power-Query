# -*- mode: python ; coding: utf-8 -*-
"""Spec PyInstaller de PyQuery — .exe one-file Windows, sans console.

Build :
    .venv\\Scripts\\python.exe -m PyInstaller --noconfirm pyquery.spec
Sortie : dist/PyQuery.exe

Pièges couverts ici :
- traductions Qt : main.py charge qtbase via QTranslator ; sans les
  .qm dans `datas`, l'i18n casse silencieusement dans l'exe (boutons
  standard en anglais). collect_data_files les place sous
  PySide6/translations/, là où QLibraryInfo les cherche une fois gelé ;
- moteurs Excel de pandas importés dynamiquement (openpyxl, xlrd) :
  l'analyse statique peut les manquer → hiddenimports explicites ;
- plugins Qt (dont platforms/qwindows.dll) : inclus automatiquement par
  les hooks PySide6 de PyInstaller ≥ 6 — vérifié par l'autotest
  (`PyQuery.exe --selftest`), qui ouvre une vraie fenêtre.
"""

from PyInstaller.utils.hooks import collect_data_files

# qtbase_*.qm : toutes les langues (≈ 200 Ko chacune) — la locale du
# système de l'utilisateur final n'est pas connue au moment du build.
datas = collect_data_files("PySide6", includes=["translations/qtbase_*.qm"])

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=["openpyxl", "xlrd"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "pytest", "IPython"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="PyQuery",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,          # UPX aggrave les faux positifs antivirus
    console=False,      # mode --windowed : pas de fenêtre console
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
