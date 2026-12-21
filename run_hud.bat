@echo off
cd /d "%~dp0"
set PYTHONPATH=%CD%;%CD%\src
call .venv\Scripts\activate
start http://127.0.0.1:8000
uvicorn src.deadzone.api.main:app --port 8000