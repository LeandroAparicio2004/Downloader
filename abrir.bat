@echo off
cd /d "%~dp0"
py -m pip install -U "yt-dlp[default]" customtkinter
py downloader.py
pause