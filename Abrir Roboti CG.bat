@echo off
rem Reinicia Roboti CG: cierra el servidor que este en marcha en el puerto 8770 y arranca uno nuevo.
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /r /c:":8770 .*LISTENING"') do taskkill /F /PID %%p >nul 2>&1
timeout /t 1 /nobreak >nul
set "PYW=C:\Python314\pythonw.exe"
if not exist "%PYW%" set "PYW=pythonw"
start "" "%PYW%" "%~dp0roboti_cg.py" --servir --reiniciar
