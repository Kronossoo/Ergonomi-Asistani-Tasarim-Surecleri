@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul

REM ============================================================================
REM Yapay Zekâ Destekli Postür Ergonomisi Asistanı — Tek Tıkla Windows .exe Derleyici
REM
REM Kullanım:
REM   scripts\build_windows.bat           -> Varsayılan: onedir (hızlı açılış, taşınabilir klasör)
REM   scripts\build_windows.bat onedir    -> dist\ErgonomiAsistani\ErgonomiAsistani.exe
REM   scripts\build_windows.bat onefile   -> dist\ErgonomiAsistani.exe (tek dosya dağıtım)
REM   scripts\build_windows.bat both      -> Her iki çıktıyı da sırayla üretir
REM ============================================================================

cd /d "%~dp0\.."
set "MODE=%~1"
if "%MODE%"=="" set "MODE=onedir"

if /I not "%MODE%"=="onedir" if /I not "%MODE%"=="onefile" if /I not "%MODE%"=="both" (
    echo [HATA] Gecersiz derleme modu: "%MODE%"
    echo Kullanim: scripts\build_windows.bat [onedir ^| onefile ^| both]
    exit /b 1
)

echo ============================================================================
echo  Postur Ergonomisi Asistani - Windows .exe Derleme Baslatiliyor (%MODE%)
echo ============================================================================

REM MediaPipe 0.10.21 Windows wheel destegi icin Python 3.10 / 3.11 / 3.12 tercih et
set "PY_CMD="
where py >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    py -3.10 --version >nul 2>nul && set "PY_CMD=py -3.10"
    if "!PY_CMD!"=="" (py -3.11 --version >nul 2>nul && set "PY_CMD=py -3.11")
    if "!PY_CMD!"=="" (py -3.12 --version >nul 2>nul && set "PY_CMD=py -3.12")
)
if "%PY_CMD%"=="" (
    where python >nul 2>nul
    if %ERRORLEVEL% EQU 0 (
        set "PY_CMD=python"
    ) else (
        echo [HATA] Python bulunamadi! Lutfen Python 3.10 - 3.12 kurun ve PATH'e ekleyin.
        pause
        exit /b 1
    )
)

echo [1/6] Kullanilan Python: %PY_CMD%
%PY_CMD% --version

if not exist ".venv_win\Scripts\python.exe" (
    echo [2/6] Sanal ortam olusturuluyor (.venv_win)...
    %PY_CMD% -m venv .venv_win
    if %ERRORLEVEL% NEQ 0 (
        echo [HATA] Sanal ortam olusturulamadi.
        pause
        exit /b 1
    )
) else (
    echo [2/6] Mevcut sanal ortam kullaniliyor (.venv_win)...
)

set "VENV_PY=.venv_win\Scripts\python.exe"
set "VENV_PYINSTALLER=.venv_win\Scripts\pyinstaller.exe"

echo [3/6] Bagimliliklar kuruluyor (mediapipe==0.10.21, PyQt6, OpenCV, PyInstaller)...
"%VENV_PY%" -m pip install --upgrade pip wheel setuptools
"%VENV_PY%" -m pip install -r requirements.txt
if %ERRORLEVEL% NEQ 0 (
    echo [HATA] Bagimlilik kurulumu basarisiz oldu! Python surumunuzun 3.10-3.12 oldugunu dogrulayin.
    pause
    exit /b 1
)

echo [4/6] Windows .ico uygulama ikonu hazirlaniyor...
"%VENV_PY%" scripts\generate_icon.py
if %ERRORLEVEL% NEQ 0 (
    echo [HATA] Ikon uretimi basarisiz oldu!
    pause
    exit /b 1
)

echo [5/6] Birim testleri calistiriliyor (pytest)...
"%VENV_PY%" -m pytest -v
if %ERRORLEVEL% NEQ 0 (
    echo [HATA] Birim testleri basarisiz oldu! Paketleme durduruldu.
    pause
    exit /b 1
)

echo [6/6] PyInstaller ile .exe paketleniyor...

if /I "%MODE%"=="onedir" (
    call :build_onedir
    if %ERRORLEVEL% NEQ 0 exit /b 1
) else if /I "%MODE%"=="onefile" (
    call :build_onefile
    if %ERRORLEVEL% NEQ 0 exit /b 1
) else if /I "%MODE%"=="both" (
    call :build_onedir
    if %ERRORLEVEL% NEQ 0 exit /b 1
    call :build_onefile
    if %ERRORLEVEL% NEQ 0 exit /b 1
)

echo.
echo ============================================================================
echo  DERLEME BASARIYLA TAMAMLANDI!
if exist "dist\ErgonomiAsistani\ErgonomiAsistani.exe" (
    echo   [onedir]  dist\ErgonomiAsistani\ErgonomiAsistani.exe
    echo   [demo]    dist\ErgonomiAsistani\Demo_Modunda_Calistir.bat
)
if exist "dist\ErgonomiAsistani.exe" (
    echo   [onefile] dist\ErgonomiAsistani.exe
    echo   [demo]    dist\Demo_Modunda_Calistir_OneFile.bat
)
echo ============================================================================
exit /b 0

:build_onedir
echo   -> [onedir] Klasor modunda derleniyor...
set "ERGONOMI_BUILD_MODE=onedir"
"%VENV_PYINSTALLER%" --noconfirm --clean ergonomi_asistani.spec
if %ERRORLEVEL% NEQ 0 (
    echo [HATA] onedir PyInstaller derlemesi basarisiz oldu!
    exit /b 1
)
(
    echo @echo off
    echo start "" "%%~dp0ErgonomiAsistani.exe" --demo
) > "dist\ErgonomiAsistani\Demo_Modunda_Calistir.bat"
exit /b 0

:build_onefile
echo   -> [onefile] Tek dosya modunda derleniyor...
set "ERGONOMI_BUILD_MODE=onefile"
"%VENV_PYINSTALLER%" --noconfirm --clean ergonomi_asistani.spec
if %ERRORLEVEL% NEQ 0 (
    echo [HATA] onefile PyInstaller derlemesi basarisiz oldu!
    exit /b 1
)
(
    echo @echo off
    echo start "" "%%~dp0ErgonomiAsistani.exe" --demo
) > "dist\Demo_Modunda_Calistir_OneFile.bat"
exit /b 0
