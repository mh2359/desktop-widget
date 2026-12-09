@echo off
rem Build DesktopWidget.exe into the dist folder
cd /d "%~dp0"
if not exist .venv (
  python -m venv .venv
  .venv\Scripts\python -m pip install -r requirements.txt pyinstaller
)
.venv\Scripts\python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name DesktopWidget --icon assets\icon.ico --version-file version_info.txt ^
  --add-data "assets;assets" widget.pyw
echo.
echo Done: dist\DesktopWidget.exe
