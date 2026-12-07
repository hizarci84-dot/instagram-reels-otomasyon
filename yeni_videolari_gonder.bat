@echo off
chcp 65001 > nul
title Yeni Wox Reels Videolarini GitHub'a Gonder
cd /d "%~dp0"
echo ====================================================================
echo  Masaustundeki 'Wox Tarzi Reels (9x16)' klasoru taranip esitleniyor...
echo ====================================================================
python oto_reels_sync.pyw --once
git pull --rebase origin main
git add REELS_VIDEOLARI reels_katalogu.json yuklenenler.json
git commit -m "Yeni Reels videolari eklendi"
git push origin main
echo.
echo [TAMAMLANDI] Yeni videolar basariyla GitHub bulut sistemine gonderildi!
pause
