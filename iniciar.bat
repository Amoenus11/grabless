@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
if exist "%~dp0.venv\Scripts\python.exe" (set PY="%~dp0.venv\Scripts\python.exe") else (set PY="%~dp0..\.venv\Scripts\python.exe")
if not exist %PY% (
  echo No encuentro el entorno de Python. Ejecuta primero instalar.bat
  pause
  exit /b 1
)
%PY% main.py %*
pause
