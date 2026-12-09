@echo off
chcp 65001 >nul
title 最新存档跳转
echo 这个窗口会一直留着。
echo 每次按回车，都重新查找数字最大的 saveN.json，并另存为下一个编号。
echo 存档目录使用环境变量 APPDATA 下的 IsekaiNTRInn\save。
echo 若刚生成的文件仍是编号最大的，下一次回车会处理它。
echo 关闭窗口，或按 Ctrl+C，即可结束。
echo.

:loop
set "_dummy="
set /p _dummy=按回车处理当前数字最大的存档：
py "%~dp0weekend_skip.py" --latest --no-pause
echo.
goto loop
