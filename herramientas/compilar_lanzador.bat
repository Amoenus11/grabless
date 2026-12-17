@echo off
rem Crea Grabless.exe con el compilador de C# que ya viene en Windows (.NET Framework 4). No descarga nada.
cd /d "%~dp0.."
set CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe
set ICONO=
if exist docs\grabless.ico set ICONO=/win32icon:docs\grabless.ico
"%CSC%" /nologo /target:winexe /optimize+ /out:Grabless.exe %ICONO% /r:System.Windows.Forms.dll herramientas\lanzador.cs
