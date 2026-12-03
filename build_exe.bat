@echo off
REM Builds AMS.exe (run this on Windows with Python 3.9+ installed)
pip install pyinstaller
pyinstaller --onefile --noconsole --name AMS main.py
echo.
echo Done. Your file is dist\AMS.exe
pause
