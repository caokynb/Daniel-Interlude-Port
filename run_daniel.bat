@echo off
setlocal
set "ROOT_DIR=%~dp0"
set "PY_BIN=%ROOT_DIR%.venv\Scripts\pythonw.exe"
if /I "%~1"=="--console" set "PY_BIN=%ROOT_DIR%.venv\Scripts\python.exe"
if not exist "%PY_BIN%" set "PY_BIN=%ROOT_DIR%.venv\Scripts\python.exe"
if not exist "%PY_BIN%" (
  echo Virtual environment not found at "%ROOT_DIR%.venv".
  exit /b 1
)
if /I "%~1"=="--console" (
  "%PY_BIN%" "%ROOT_DIR%src\daniel.py" %2 %3 %4
) else (
  start "" "%PY_BIN%" "%ROOT_DIR%src\daniel.py" %*
)
