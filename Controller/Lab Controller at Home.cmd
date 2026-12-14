@echo off
rem Lab Controller on a computer without the instruments: saved runs only (docs/home_mode.md).
start "" pythonw "%~dp0keep_running.pyw" --home
