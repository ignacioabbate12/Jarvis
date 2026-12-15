@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Actualizar J.A.R.V.I.S.
REM Todo en una sola linea: asi el .bat se puede actualizar a si mismo sin romperse.
py -3.12 actualizar.py & exit /b
