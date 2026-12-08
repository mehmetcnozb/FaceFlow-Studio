@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0kurulum.ps1"
if errorlevel 1 (
  echo Kurulum tamamlanamadi. Ekrandaki hata mesajini kontrol edin.
) else (
  echo Kurulum tamamlandi. BASLAT.bat dosyasini acabilirsiniz.
)
pause
