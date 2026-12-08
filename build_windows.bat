@echo off
setlocal
cd /d "%~dp0"
title Build Import Cost Manager Premium
echo Installing requirements...
python -m pip install --upgrade pip
if errorlevel 1 goto failed
python -m pip install -r requirements.txt
if errorlevel 1 goto failed
python -m pip install pyinstaller
if errorlevel 1 goto failed
echo Building Windows application...
python -m PyInstaller --noconfirm --clean --windowed --name ImportCostManager --add-data "assets;assets" main.py
if errorlevel 1 goto failed
echo.
echo BUILD COMPLETE!
echo EXE: dist\ImportCostManager\ImportCostManager.exe
echo Keep the entire ImportCostManager folder together.
goto done
:failed
echo.
echo BUILD FAILED. Read the error above and share a screenshot.
:done
pause
endlocal
