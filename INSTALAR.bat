@echo off
cd /d "%~dp0"
title Buzz! El Mega Concurso - instalar mod

set PY=
py -3 --version >nul 2>nul && set PY=py -3
if not defined PY ( python --version >nul 2>nul && set PY=python )

if not defined PY (
  echo.
  echo No tienes Python instalado. Hace falta una sola vez ^(es gratis^).
  echo.
  choice /C SN /M "Quieres que lo instale ahora"
  if errorlevel 2 goto sinpython
  winget install -e --id Python.Python.3.12
  echo.
  echo Cierra esta ventana y vuelve a abrir INSTALAR.bat.
  pause
  exit /b
)

%PY% herramientas\instalar_mod.py %*
echo.
pause
exit /b

:sinpython
echo.
echo Instala Python desde https://www.python.org/downloads/ ^(marca "Add python.exe to PATH"^) y vuelve a abrir INSTALAR.bat.
pause
