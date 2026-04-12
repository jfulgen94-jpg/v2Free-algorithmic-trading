@echo off
if "%PINGGY_TOKEN%"=="" (
	echo [v2Free] ERROR: Define la variable PINGGY_TOKEN antes de ejecutar este script.
	echo Ejemplo: set PINGGY_TOKEN=tu_token_aqui
	exit /b 1
)
echo [v2Free] Starting Pinggy tunnel to port 8888...
ssh -p 443 -R0:127.0.0.1:8888 -o StrictHostKeyChecking=no -o ServerAliveInterval=30 -tt %PINGGY_TOKEN%@free.pinggy.io
echo [v2Free] Tunnel disconnected. Press any key to retry...
pause