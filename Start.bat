@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -3 -m venv .venv
if not exist .venv\Scripts\hh-applicant-tool.exe .venv\Scripts\python.exe -m pip install -e . || goto end
.venv\Scripts\python.exe panel.py
:end
pause
