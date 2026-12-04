@echo off
setlocal EnableExtensions
title Current Mods Display - Development Link

rem Link this repository into the isolated portable Factorio development install.
rem The repository path is taken from this script's location.

set "SOURCE=%~dp0"
if "%SOURCE:~-1%"=="\" set "SOURCE=%SOURCE:~0,-1%"

set "FACTORIO_ROOT=%USERPROFILE%\factorio-dev"
set "FACTORIO_EXE=%FACTORIO_ROOT%\bin\x64\factorio.exe"
set "MODS_DIR=%FACTORIO_ROOT%\mods"

echo.
echo Current Mods Display - development link
echo ---------------------------------------
echo Repository: "%SOURCE%"
echo Factorio:   "%FACTORIO_ROOT%"
echo.

if not exist "%SOURCE%\info.json" (
    echo ERROR: info.json was not found beside this script.
    echo Put this script in the root of the mod repository.
    goto failed
)

if not exist "%FACTORIO_EXE%" (
    echo ERROR: Portable Factorio was not found at:
    echo "%FACTORIO_EXE%"
    goto failed
)

rem Read the internal mod name from info.json rather than relying on the
rem repository folder name.
for /f "usebackq delims=" %%N in (`powershell -NoProfile -Command "$info = Get-Content -Raw -LiteralPath $env:SOURCE ^| ConvertFrom-Json; if ($info.name -notmatch '^[A-Za-z0-9_-]+$') { exit 1 }; $info.name"`) do set "MOD_NAME=%%N"

if not defined MOD_NAME (
    echo ERROR: Could not read a valid mod name from info.json.
    goto failed
)

set "DEST=%MODS_DIR%\%MOD_NAME%"

if not exist "%MODS_DIR%" (
    mkdir "%MODS_DIR%" 2>nul
    if errorlevel 1 (
        echo ERROR: Could not create the Factorio mods directory.
        goto failed
    )
)

if exist "%DEST%" goto check_existing_link
goto create_link

:check_existing_link
rem Exit code 0 = already points here; 2 = ordinary directory;
rem 3 = a junction or symlink pointing somewhere else.
powershell -NoProfile -Command "$item = Get-Item -LiteralPath $env:DEST -Force -ErrorAction Stop; if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -eq 0) { exit 2 }; $target = [string]$item.Target; if (-not $target) { exit 3 }; if ([IO.Path]::GetFullPath($target).TrimEnd('\') -ieq [IO.Path]::GetFullPath($env:SOURCE).TrimEnd('\')) { exit 0 }; exit 3"

if errorlevel 3 goto different_link
if errorlevel 2 goto occupied
if errorlevel 1 goto different_link
goto already_linked

:create_link
echo Creating directory junction...
mklink /J "%DEST%" "%SOURCE%"
if errorlevel 1 goto failed

echo.
echo SUCCESS: development link created.
echo "%DEST%" now points to:
echo "%SOURCE%"
goto instructions

:already_linked
echo The development link already points to this repository.
goto instructions

:occupied
echo ERROR: The destination already exists as a normal directory:
echo "%DEST%"
echo Nothing has been changed. The script will not overwrite it.
goto failed

:different_link
echo ERROR: The destination already exists but does not point to this repository:
echo "%DEST%"
echo Nothing has been changed.
echo If it is an old junction, close Factorio and remove the junction itself with:
echo rmdir "%DEST%"
echo Then run this script again.
goto failed

:instructions
echo.
echo Next:
echo 1. Start the portable Factorio executable:
echo    "%FACTORIO_EXE%"
echo 2. Open Mods, enable Current Mods Display if it is not enabled, and restart.
echo 3. Load a save and check the ticker.
goto success

:failed
set "RESULT=1"
goto finish

:success
set "RESULT=0"

:finish
echo.
pause
exit /b %RESULT%
