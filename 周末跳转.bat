@echo off
chcp 65001 >nul
rem 双击：按环境变量 APPDATA 找到 IsekaiNTRInn\save，再选择槽位编号。
rem 也可以把存档 json 拖到本 bat 上，或传入槽位编号，例如：周末跳转.bat 0 4
py "%~dp0weekend_skip.py" %*
if errorlevel 1 pause
