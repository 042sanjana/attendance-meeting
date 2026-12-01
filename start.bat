@echo off
setlocal
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe (
  echo Virtual environment not found. Run install.bat once first.
  exit /b 1
)

if exist .env (
  for /f "usebackq eol=# tokens=1,* delims==" %%A in (".env") do (
    if not "%%A"=="" set "%%A=%%B"
  )
)

start "Attendance + ODC + Hierarchy API" cmd /k "cd /d "%~dp0backend" && ..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"
start "Meeting Notes API" cmd /k "cd /d "%~dp0backend\meeting-backend" && "..\..\.venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port 8001 --reload"
start "Workforce Management Frontend" cmd /k "cd /d "%~dp0frontend" && npm run dev"

echo Attendance API: http://127.0.0.1:8000
 echo Meeting API: http://127.0.0.1:8001
 echo Frontend: http://localhost:5173
endlocal
