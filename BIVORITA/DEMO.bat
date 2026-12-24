@echo off
rem Abre Bivorita con un ranking vacio (carpeta .demo).
rem Si falta el ejecutable, lo compila con GCC.
cd /d "%~dp0"
if exist bivorita.exe goto jugar
where gcc >nul 2>nul
if errorlevel 1 goto singcc
gcc -I include -o bivorita.exe src/main.c src/snake.c src/tablero.c src/teclado.c src/visuales.c src/jugadores.c
if errorlevel 1 goto error
:jugar
if not exist .demo mkdir .demo
if exist .demo\ranking.txt del .demo\ranking.txt
cd .demo
..\bivorita.exe
exit /b
:singcc
echo Falta bivorita.exe y no se encontro GCC para compilarlo.
:error
pause
exit /b 1
