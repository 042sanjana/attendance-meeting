@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
  where python >nul 2>nul || (echo Python 3.11 or newer is required. & exit /b 1)
)

if not exist .venv (
  echo Creating Python virtual environment...
  py -3.11 -m venv .venv 2>nul || python -m venv .venv
)

call .venv\Scripts\activate.bat
python -m pip install --upgrade pip setuptools wheel
python -m pip install -r requirements.txt

cd /d "%~dp0frontend"
where npm >nul 2>nul || (echo Node.js and npm are required. & exit /b 1)
call npm install

cd /d "%~dp0"
echo.
echo Installation complete.
echo Run start.bat to launch the application.
endlocal
