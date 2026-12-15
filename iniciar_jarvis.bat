@echo off
chcp 65001 >nul
cd /d "%~dp0"
title J.A.R.V.I.S.
py -3.12 jarvis.py
echo.
echo Jarvis se cerro. Si hubo un error, esta arriba.
pause
