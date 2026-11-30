@echo off
cd /d "%~dp0"
if "%~1"=="" if exist "dist\atual\PixelArtStudio\PixelArtStudio.exe" (
  start "" "%~dp0dist\atual\PixelArtStudio\PixelArtStudio.exe"
  exit /b 0
)
if "%~1"=="" if exist "dist\mcp-ao-vivo\PixelArtStudio\PixelArtStudio.exe" (
  start "" "%~dp0dist\mcp-ao-vivo\PixelArtStudio\PixelArtStudio.exe"
  exit /b 0
)
if "%~1"=="" if exist "dist\PixelArtStudio\PixelArtStudio.exe" (
  start "" "%~dp0dist\PixelArtStudio\PixelArtStudio.exe"
  exit /b 0
)
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m pixelstudio %*
) else (
  python -m pixelstudio %*
)
if errorlevel 1 (
  echo.
  echo Se faltam dependencias, execute: python -m pip install -r requirements.txt
  pause
)
