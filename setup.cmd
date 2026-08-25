@echo off
setlocal
cd /d "%~dp0"
py -m venv .venv || exit /b 1
call .venv\Scripts\activate.bat || exit /b 1
python -m pip install --upgrade pip || exit /b 1
python -m pip install -r requirements.txt || exit /b 1
echo.
echo Ambiente pronto. Avvia con run_app.cmd
pause
