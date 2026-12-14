# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas = [('assets', 'assets'), ('ship_profiles.json', '.')]
binaries = []
hiddenimports = [
    'customtkinter', 'PIL', 'PIL.Image', 'PIL.ImageTk', 'PIL._tkinter_finder',
    'tkinter', 'tkinter.ttk', 'tkinter.filedialog', 'tkinter.messagebox',
    'openpyxl', 'numpy',
    'core', 'core.engine', 'core.rules', 'core.rules.dnv', 'core.rules.abs',
    'core.models', 'core.registry',
    'apps.desktop_gui', 'apps.desktop_gui.workspaces', 'apps.desktop_gui.data_bus',
    'apps.desktop_gui.dynamic_form',
    'apps.desktop_gui.views.dnv.min_thickness_cal',
    'apps.desktop_gui.views.dnv.bracket_ui',
    'apps.desktop_gui.views.dnv.bracket_pages',
    'apps.desktop_gui.views.dnv.bow_impact_ui',
    'apps.desktop_gui.views.dnv.bow_scantling_ui',
    'apps.desktop_gui.views.dnv.bottom_slamming_ui',
    'apps.desktop_gui.views.dnv.stern_slamming_ui',
    'apps.desktop_gui.views.dnv.sloshing_pressure_ui',
    'apps.desktop_gui.views.dnv.large_tank_impact_ui',
    'apps.desktop_gui.views.dnv.sloshing_scantling_ui',
    'apps.desktop_gui.views.dnv.wheel_loading_ui',
    'apps.desktop_gui.views.dnv.acceleration_ui',
    'apps.desktop_gui.views.dnv.special_hull_structures_ui',
    'apps.desktop_gui.views.dnv.welding_ui',
    'apps.desktop_gui.views.abs.ui',
    'apps.desktop_gui.views.abs.tank_bulkhead',
]
hiddenimports += collect_submodules('apps.desktop_gui')
hiddenimports += collect_submodules('core')
tmp_ret = collect_all('customtkinter')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['C:/Users/Administrator/Desktop/code/ShipCalcTools/Ship_Calc_main.py'],
    pathex=['C:/Users/Administrator/Desktop/code/ShipCalcTools'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['PySide6', 'PyQt6', 'PySide2', 'PyQt5', 'shiboken6', 'matplotlib.backends.backend_qtagg', 'matplotlib.backends.backend_qt5agg', 'matplotlib.backends.qt_compat', 'IPython', 'jedi', 'notebook', 'nbformat', 'nbconvert', 'zmq', 'tornado', 'sqlite3', 'pytest'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='ShipRulesCalculator',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['C:/Users/Administrator/Desktop/code/ShipCalcTools/assets/images/branding/logo.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='ShipRulesCalculator',
)
