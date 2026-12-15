# PyInstaller spec: one-file executable with the seed data and the built front end inside.
# Build: cd backend && uv run pyinstaller PikeQuote.spec   (after scripts/build_frontend.sh)
from PyInstaller.utils.hooks import collect_submodules

hidden = collect_submodules("uvicorn") + collect_submodules("app") + ["reportlab.graphics.barcode"]

a = Analysis(
    ["launcher.py"],
    pathex=["."],
    datas=[("eval", "eval"), ("app/seed", "app/seed"), ("app/static", "app/static")],
    hiddenimports=hidden,
    excludes=["tkinter", "pytest", "hypothesis", "mypy", "ruff"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="PikeQuote", console=True, upx=False, icon=None)
