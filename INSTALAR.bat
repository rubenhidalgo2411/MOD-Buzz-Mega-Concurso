@echo off
cd /d "%~dp0"
title Buzz! El Mega Concurso - instalar mod
set PY=
py -3 --version >nul 2>nul && set PY=py -3
if not defined PY python --version >nul 2>nul && set PY=python
if defined PY %PY% herramientas\instalar_mod.py %*
if defined PY echo.
if defined PY pause
if defined PY exit /b
echo.
echo No tienes Python instalado. Hace falta una sola vez, es gratis.
echo Puedes instalarlo tu desde https://www.python.org/downloads/ (marca "Add python.exe to PATH").
echo.
choice /C SN /M "Quieres que lo instale ahora con winget"
set ELEGIDO=%errorlevel%
if %ELEGIDO%==2 echo Vale. Instala Python y vuelve a abrir INSTALAR.bat.
if %ELEGIDO%==2 pause
if %ELEGIDO%==2 exit /b
winget install -e --id Python.Python.3.12
echo.
echo Cierra esta ventana y vuelve a abrir INSTALAR.bat.
pause
