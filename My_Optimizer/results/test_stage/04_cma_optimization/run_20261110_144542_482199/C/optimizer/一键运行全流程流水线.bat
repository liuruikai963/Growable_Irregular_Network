@echo off
setlocal
chcp 65001 >nul
set "PYTHONIOENCODING=utf-8:backslashreplace"
pushd "%~dp0" || exit /b 1
python -u pipeline_launch.py %*
set "pipeline_exit=%errorlevel%"
popd
pause
exit /b %pipeline_exit%
