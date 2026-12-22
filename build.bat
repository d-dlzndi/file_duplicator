@echo off
@chcp 65001 1> NUL 2> NUL

cd /d %~dp0

@REM  uv sync
@REM  uv run hatch build --hooks-only

uv run pyinstaller  --noconfirm  --noconsole  --onedir  --clean  --name "File-Duplicator"  --add-data "app_icon.ico;."  --icon="app_icon.ico"  main.py

uv run pyinstaller --noconfirm --noconsole --onefile --clean --name "updater" src/updater/updater.py

@REM 자동 업데이트를 위해 updater.exe를 앱 폴더에 포함 (release.yml과 동일한 구성)
copy /Y "dist\updater.exe" "dist\File-Duplicator\updater.exe"
