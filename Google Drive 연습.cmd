@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist "runtime\pythonw.exe" (
  echo Extract the entire ZIP first.
  pause
  exit /b 1
)
set "MOONFOREST_HOME=%LOCALAPPDATA%\StoryDotCloudPractice"
start "" "runtime\pythonw.exe" -B -X utf8 "app.py" --mobile-cloud
