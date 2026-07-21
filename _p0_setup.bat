@echo off
echo === Phase 0: Environment Setup ===
echo.

cd /d C:\Users\TOSHIBA\Documents\talk-ai

echo --- Python version ---
python --version
echo.

echo --- uv version ---
uv --version
echo.

echo --- Creating .venv with Python 3.11 ---
uv venv .venv --python 3.11
echo venv exit: %ERRORLEVEL%
echo.

echo --- Installing dependencies from lock file ---
uv sync --frozen
echo sync exit: %ERRORLEVEL%
echo.

echo --- Verifying venv Python ---
.venv\Scripts\python.exe --version
echo.

echo --- Testing app import (syntax check only) ---
.venv\Scripts\python.exe -m py_compile app\asgi.py
echo asgi.py compile: %ERRORLEVEL%
.venv\Scripts\python.exe -m py_compile app\router.py
echo router.py compile: %ERRORLEVEL%
.venv\Scripts\python.exe -m py_compile app\services\task.py
echo task.py compile: %ERRORLEVEL%
echo.

echo === Phase 0 complete ===
