from pathlib import Path
import re

root = Path(SPECPATH)
resources = root / "resources"

analysis = Analysis(
    [str(root / "main.py")],
    pathex=[str(root)],
    binaries=[],
    datas=[(str(resources), "resources")],
    hiddenimports=[],
    excludes=[],
    noarchive=False,
)
# QtCore uses the Windows ICU ABI. Keep unrelated ICU builds on PATH out of the bundle.
analysis.binaries = [
    entry for entry in analysis.binaries
    if not re.fullmatch(r"icu(?:uc|in|dt)?\d*\.dll", Path(entry[0]).name, re.IGNORECASE)
]
pyz = PYZ(analysis.pure)

exe = EXE(
    pyz,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    [],
    name="AccountPro",
    icon=str(resources / "app.ico"),
    version=str(resources / "version_info.txt"),
    console=False,
    upx=False,
)
