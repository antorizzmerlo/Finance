@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente non trovato. Esegui prima setup.cmd
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pytest || exit /b 1
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --name GestionaleFinanziarioV3 --collect-all PySide6 --add-data "data\migrations;data\migrations" main.py || exit /b 1
echo.
echo EXE creato in dist\GestionaleFinanziarioV3
echo Per creare anche il setup installa Inno Setup e lancia scripts\build_installer.ps1
pause
