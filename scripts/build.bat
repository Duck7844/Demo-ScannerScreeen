@echo off
REM Build script using PyInstaller
pyinstaller --noconsole --onefile --name Scanner --add-data "config;config" --icon assets/icon.ico app.py
echo Build finished.
