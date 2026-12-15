@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Instalador de J.A.R.V.I.S.
echo.
echo  ==========================================
echo     Instalador de J.A.R.V.I.S.
echo  ==========================================
echo.

REM Jarvis necesita Python 3.12 de 64 bits (las librerias de voz no existen para 32 bits).
set "PY=py -3.12"
set "CHEQUEO=import struct,sys; sys.exit(0 if struct.calcsize('P')==8 and getattr(sys,'_is_gil_enabled',lambda:True)() else 1)"

REM ---- 1. Python 3.12 de 64 bits ----
%PY% -c "%CHEQUEO%" >nul 2>nul
if not errorlevel 1 goto python_ok

echo [1/4] Falta Python 3.12 de 64 bits. Lo instalo...
where py >nul 2>nul
if not errorlevel 1 (
    py install 3.12 >nul 2>nul
    %PY% -c "%CHEQUEO%" >nul 2>nul
    if not errorlevel 1 goto python_ok
)
winget install -e --id Python.Python.3.12 --architecture x64 --accept-package-agreements --accept-source-agreements
echo.
echo  Python 3.12 quedo instalado. CERRA esta ventana y volve a abrir instalar.bat
echo  para seguir con la instalacion.
pause
exit /b

:python_ok
echo [1/4] Python 3.12 (64 bits): OK

REM ---- 2. Ollama ----
where ollama >nul 2>nul
if errorlevel 1 (
    if not exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" (
        echo [2/4] Instalando Ollama, el cerebro local...
        winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements
    )
)
echo [2/4] Ollama: OK

REM ---- 3. Librerias de Python (solo paquetes ya armados, nada para compilar) ----
echo [3/4] Instalando las librerias de Jarvis (tarda unos minutos)...
%PY% -m pip install --upgrade pip
%PY% -m pip install --prefer-binary -r requirements.txt
if errorlevel 1 (
    echo.
    echo  Hubo un error instalando las librerias. Mandale una captura a quien te paso Jarvis.
    pause
    exit /b
)

REM ---- 4. Configuracion ----
echo [4/4] Configuracion
%PY% configurar.py
echo.
echo  Listo. Se abrio la ventana de Ajustes de Jarvis.
pause
