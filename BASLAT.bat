@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Once KUR.bat dosyasini calistirin.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" "photo_sorter_app\main.py"
if errorlevel 1 pause
