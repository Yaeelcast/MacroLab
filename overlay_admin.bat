@echo off
cd /d "%~dp0"
rem Abre el overlay; pide permisos de administrador solo (acepta el aviso de Windows).
python main.py overlay %*
