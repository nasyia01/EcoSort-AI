@echo off
title EcoSort AI - Web Server
cd /d "%~dp0"
echo Menyalakan EcoSort AI di http://localhost:8501 ...
echo Jangan tutup jendela ini selama website digunakan.
echo.
venv\Scripts\streamlit.exe run app.py --server.port 8501
pause
