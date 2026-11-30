# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

packaging = Path(SPECPATH)

a = Analysis(
    [str(packaging / 'run_studio.py')],
    pathex=[str(packaging.parent)],
    datas=[(str(packaging.parent / 'pixelstudio' / 'prompts' / '*.txt'), 'pixelstudio/prompts')],
    excludes=['torch', 'tkinter', 'matplotlib'],
)
pyz = PYZ(a.pure)

desktop = EXE(
    pyz, a.scripts, [], exclude_binaries=True,
    name='PixelArtStudio', console=False, icon=str(packaging / 'studio.ico'),
)
command = EXE(
    pyz, a.scripts, [], exclude_binaries=True,
    name='PixelArtStudioMcp', console=True, icon=str(packaging / 'studio.ico'),
)
coll = COLLECT(desktop, command, a.binaries, a.datas, name='PixelArtStudio')
