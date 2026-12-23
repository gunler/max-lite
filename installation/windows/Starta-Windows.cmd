@echo off
rem Opens its own window, which is MAX Lite as long as it is open.
start "MAX Lite" "%~dp0windows\python\python.exe" "%~dp0windows\starta.py" %*
