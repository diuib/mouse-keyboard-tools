@echo off
pushd "%~dp0" || exit /b 1
python -B native.py --steady
if errorlevel 1 pause
popd
