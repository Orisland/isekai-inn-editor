@echo off
cd /d "%~dp0"
if exist "%~dp0存档工具.exe" (
  start "" "%~dp0存档工具.exe"
  exit /b 0
)
where pyw >nul 2>&1
if %errorlevel%==0 (
  start "" pyw "%~dp0save_editor.py"
  exit /b 0
)
py "%~dp0save_editor.py"
if errorlevel 1 pause
