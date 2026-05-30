@echo off
:: Force current directory to be the folder containing this batch file
cd /d "%~dp0"

title Project EtherWave Launcher
echo ======================================================
echo          Project EtherWave - Audio Streamer
echo ======================================================
echo.

echo [Launcher] Checking system path...
where python >nul 2>&1
if %errorlevel% neq 0 goto ERROR_NO_PYTHON

:: Check if .venv folder exists
if not exist .venv goto CREATE_VENV
goto ACTIVATE_VENV

:CREATE_VENV
echo [Launcher] Preparing isolated workspace environment (.venv)...
python -m venv .venv
if %errorlevel% neq 0 goto ERROR_VENV_FAILED
goto ACTIVATE_VENV

:ACTIVATE_VENV
echo [Launcher] Activating workspace sandbox...
if not exist ".venv\Scripts\activate.bat" goto RECREATE_VENV
goto RUN_SETUP

:RECREATE_VENV
echo [Launcher] Virtual environment is corrupt. Recreating...
rmdir /s /q .venv >nul 2>&1
python -m venv .venv
if %errorlevel% neq 0 goto ERROR_RECREATION_FAILED
goto ACTIVATE_VENV

:RUN_SETUP
call .venv\Scripts\activate.bat

echo [Launcher] Checking and installing dependencies (quiet mode)...
pip install -r requirements.txt
if %errorlevel% neq 0 goto ERROR_PIP_FAILED

echo.
echo [Launcher] Starting Project EtherWave Server...
echo ======================================================
echo.

:: Run app
python app.py
if %errorlevel% neq 0 goto ERROR_RUN_FAILED
goto END

:ERROR_NO_PYTHON
echo.
echo ------------------------------------------------------
echo [CRITICAL ERROR] Python was not found on your system!
echo ------------------------------------------------------
echo To fix this, please:
echo 1. Download Python 3.10+ from: https://www.python.org/downloads/
echo 2. Run the installer and IMPORTANT: check "Add python.exe to PATH"
echo 3. Once installed, double-click this launcher again.
echo.
pause
exit /b 1

:ERROR_VENV_FAILED
echo.
echo [CRITICAL ERROR] Failed to create a Python Virtual Environment.
echo This could be due to restricted folder permissions.
echo.
pause
exit /b 1

:ERROR_RECREATION_FAILED
echo.
echo [CRITICAL ERROR] Reconstruction of virtual environment failed.
echo.
pause
exit /b 1

:ERROR_PIP_FAILED
echo.
echo [CRITICAL ERROR] Dependency installation failed!
echo Please check your internet connection and try again.
echo.
pause
exit /b 1

:ERROR_RUN_FAILED
echo.
echo [Launcher] Server terminated unexpectedly or exited with an error.
echo.
pause
exit /b 1

:END
pause
