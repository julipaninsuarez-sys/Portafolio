@echo off
rem Demo de CHECKPOINT: doble clic y se abre en el navegador. Ver demo.py.
chcp 65001 >nul
title CHECKPOINT - demo
cd /d "%~dp0"

where py >nul 2>nul
if not errorlevel 1 (
    py -3 demo.py
    goto fin
)
where python >nul 2>nul
if not errorlevel 1 (
    python demo.py
    goto fin
)
echo No se encontro Python. Instalalo desde https://www.python.org/downloads/
echo (marcando "Add python.exe to PATH") y volve a abrir DEMO.bat.

:fin
echo.
pause
