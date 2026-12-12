@echo off
setlocal
pushd "%~dp0" || exit /b 1
python -c "import sys; sys.exit(sys.version_info.major != 3)" >nul 2>&1
if errorlevel 1 (
    echo Could not run Python 3. Check: python --version
    goto done
)
echo Checking M590. No channel change yet.
python mxswitch.py --config mouse.ini --info
if errorlevel 1 (
    echo.
    echo Wake your mouse. Listing all compatible devices for diagnosis only.
    python mxswitch.py --config diagnostic.ini --info --all
    echo If only a keyboard appears, do not switch it.
    goto done
)
echo.
echo Confirm that the device above is your M590 and has two channels.
choice /C NY /N /M "Switch now? [Y/N] "
if not "%errorlevel%"=="2" goto done
python mxswitch.py --config mouse.ini --toggle
if errorlevel 1 goto done
echo Check the mouse on the other computer, then tap Easy-Switch to return.
:done
popd
pause
