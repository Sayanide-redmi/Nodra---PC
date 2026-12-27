@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv-build312\Scripts\python.exe" (
    py -3.12 -m venv .venv-build312
    if errorlevel 1 goto :failed
)

".venv-build312\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :failed
".venv-build312\Scripts\python.exe" -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto :failed

".venv-build312\Scripts\python.exe" tools\build_windows_assets.py
if errorlevel 1 goto :failed

".venv-build312\Scripts\pyinstaller.exe" --noconfirm --onefile --windowed ^
    --name Nodra ^
    --distpath build\release-staging ^
    -p "%CD%" ^
    --icon assets\nodra-mark.ico ^
    --splash assets\nodra-startup.png ^
    --hidden-import pyi_splash ^
    --add-data "blockconsole\nodra.svg;blockconsole" ^
    --add-data "blockconsole\nodra-mark.svg;blockconsole" ^
    --add-data "blockconsole\chevron.svg;blockconsole" ^
    --add-data "blockconsole\fonts;blockconsole\fonts" ^
    --add-data "vendor;vendor" ^
    run.py
if errorlevel 1 goto :failed

if not exist "dist" mkdir "dist"
copy /Y "build\release-staging\Nodra.exe" "dist\Nodra.exe" >nul 2>nul
if errorlevel 1 (
    copy /Y "build\release-staging\Nodra.exe" "dist\Nodra-update.exe" >nul
    if errorlevel 1 goto :failed
    echo.
    echo Existing dist\Nodra.exe is open. Built update as: %~dp0dist\Nodra-update.exe
) else (
    echo.
    echo Built: %~dp0dist\Nodra.exe
)

exit /b 0

:failed
echo.
echo Nodra packaging failed. Fix the reported error and run this script again.
exit /b 1
