@echo off
rem Abre el instalador con ventana. (Lo mismo que hacer doble clic en Grabless.exe.)
chcp 65001 >nul
cd /d "%~dp0"
if exist Grabless.exe ( start "" Grabless.exe & exit /b )
py -3 -c "import sys,tkinter;assert sys.version_info>=(3,11)" 2>nul && ( start "" pyw -3 instalador.pyw & exit /b )
python -c "import sys,tkinter;assert sys.version_info>=(3,11)" 2>nul && ( start "" pythonw instalador.pyw & exit /b )
echo Falta Python 3.11 o mas nuevo. Instalalo con:   winget install -e --id Python.Python.3.12
echo o desde https://www.python.org/downloads/  y vuelve a abrir este archivo.
pause
