@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto deps

set "PY=python"
%PY% --version >nul 2>&1
if not errorlevel 1 goto makevenv

set "PY=py -3"
%PY% --version >nul 2>&1
if errorlevel 1 (
  echo.
  echo Python 3.10+ not found.
  echo Install Python 3.12 from https://www.python.org/downloads/
  echo During installation enable "Add Python to PATH".
  echo.
  pause
  exit /b 1
)

:makevenv
echo Creating virtual environment and installing dependencies...
%PY% -m venv .venv
if errorlevel 1 goto error
".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet --disable-pip-version-check
".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet --disable-pip-version-check
if errorlevel 1 goto error

:deps
".venv\Scripts\python.exe" -c "import telegram, httpx, flask, waitress" >nul 2>&1
if not errorlevel 1 goto run
echo Installing missing dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet --disable-pip-version-check
if errorlevel 1 goto error

:run
echo.
echo Запускаю Telegram-бота и Mini App. Остановить: Ctrl+C.
echo.
".venv\Scripts\python.exe" run_all.py

set "CODE=%ERRORLEVEL%"
if not "%CODE%"=="0" pause
exit /b %CODE%

:error
echo.
echo Could not prepare the environment. Check your internet connection.
pause
exit /b 1
