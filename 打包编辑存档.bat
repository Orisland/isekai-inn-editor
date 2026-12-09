@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -m PyInstaller --noconfirm --clean --onefile --windowed --name 存档工具 --distpath "%~dp0" --workpath "%~dp0build\pyi-editor" --specpath "%~dp0build" "%~dp0save_editor.py"
if errorlevel 1 (
  echo 打包失败。
  pause
  exit /b 1
)
echo.
echo 已生成 存档工具.exe。双击它即可打开，不需要配置文件，也不必再装 Python。
pause
