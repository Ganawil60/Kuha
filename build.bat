@echo off
cd /d "%~dp0"
py -m venv .venv || goto :error
call .venv\Scripts\activate.bat || goto :error
python -m pip install --upgrade pip || goto :error
python -m pip install --upgrade -r requirements.txt pyinstaller || goto :error
rem Nightly yt-dlp: site fixes arrive here before the stable release
python -m pip install --upgrade --pre "yt-dlp[default]" || goto :error
python fetch_tools.py || goto :error
python make_icon.py || goto :error
pyinstaller --noconfirm --clean --onefile --windowed --name Kuha --icon assets\kuha.ico ^
  --add-data "assets;assets" ^
  --add-binary "bin\ffmpeg.exe;bin" --add-binary "bin\ffprobe.exe;bin" --add-binary "bin\deno.exe;bin" ^
  --collect-all customtkinter --collect-all yt_dlp --collect-all yt_dlp_ejs --collect-all curl_cffi --collect-all gallery_dl ^
  kuha.py || goto :error
call :findiscc
if not defined ISCC (
  echo Installing Inno Setup, the tool that makes the installer...
  winget install -e --id JRSoftware.InnoSetup --silent --accept-package-agreements --accept-source-agreements
  call :findiscc
)
if defined ISCC (
  "%ISCC%" Kuha.iss || goto :error
  echo.
  echo Installer ready: dist\KuhaSetup.exe
) else (
  echo.
  echo No installer made. Install Inno Setup 6 from https://jrsoftware.org/isdl.php and run build.bat again.
)
echo.
echo Done. Your app is at dist\Kuha.exe
pause
exit /b 0
:error
echo.
echo Build failed. Read the messages above.
pause
exit /b 1
:findiscc
set ISCC=
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
exit /b 0
