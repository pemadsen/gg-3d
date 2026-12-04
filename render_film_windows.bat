@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Garden Grid 65 - film

rem --- find Blender ---------------------------------------------------------
set "BLENDER="
for /d %%D in ("%ProgramFiles%\Blender Foundation\Blender*") do if exist "%%D\blender.exe" set "BLENDER=%%D\blender.exe"
if not defined BLENDER if exist "%ProgramFiles(x86)%\Steam\steamapps\common\Blender\blender.exe" set "BLENDER=%ProgramFiles(x86)%\Steam\steamapps\common\Blender\blender.exe"
if not defined BLENDER for /f "delims=" %%B in ('where blender 2^>nul') do if not defined BLENDER set "BLENDER=%%B"
if not defined BLENDER goto ingen_blender
if not exist "film\render_film.py" goto forkert_mappe

:menu
cls
echo.
echo   GARDEN GRID - FILM
echo   Blender: %BLENDER%
echo.
echo   Grid 65-filmen (gåtur og drone):
echo   1  Prøve: de første 25 billeder i 1080p (start med denne)
echo   2  Hele filmen i 1080p  (ca. 2,5-3 timer på RTX 4080)
echo   3  Hele filmen i 1440p  (ca. 5 timer)
echo   4  Hele filmen i 4K     (ca. 10-12 timer)
echo   5  Saml færdige 1080p-billeder til video igen
echo   6  Storyboard (et billede pr. scene + kort, ca. 1-2 min)
echo.
echo   Byggefilmen (start småt, byg videre):
echo   7  Hele filmen i 1080p med tekster
echo   8  Storyboard
echo.
echo   Liv i haven (test):
echo   L  Vind, sommerfugle og humlebier: 8 sek. af Grid 65-filmen i 1080p (ca. 15-20 min)
echo   N  Nærbillede: sommerfugl og humlebi på solhatten, 6 sek. i 1080p (ca. 30-60 min)
echo.
echo   9  Afslut
echo.
choice /c 123456789LN /n /m "  Tast 1-9, L eller N: "
if errorlevel 11 goto naerbillede
if errorlevel 10 goto liv_test
if errorlevel 9 goto :eof
if errorlevel 8 goto byg_storyboard
if errorlevel 7 goto byg_fuld
if errorlevel 6 goto storyboard
if errorlevel 5 goto video
if errorlevel 4 goto k4
if errorlevel 3 goto qhd
if errorlevel 2 goto fuld
if errorlevel 1 goto proeve

:proeve
"%BLENDER%" -b -P film\render_film.py -- --kvalitet fuld --fra 1 --til 25
goto faerdig

:fuld
"%BLENDER%" -b -P film\render_film.py -- --kvalitet fuld
goto faerdig

:qhd
"%BLENDER%" -b -P film\render_film.py -- --kvalitet fuld --opl 2560x1440 --ud film\render_1440p --mp4 film\garden_grid_65_1440p.mp4
goto faerdig

:k4
"%BLENDER%" -b -P film\render_film.py -- --kvalitet 4k
goto faerdig

:video
"%BLENDER%" -b -P film\render_film.py -- --kvalitet fuld --kun-video
goto faerdig

:storyboard
"%BLENDER%" -b -P film\storyboard.py
if exist "film\storyboard\storyboard.html" start "" "film\storyboard\storyboard.html"
goto faerdig

:byg_fuld
"%BLENDER%" -b -P film\render_film.py -- --scene byg_scene --kvalitet fuld
goto faerdig

:byg_storyboard
"%BLENDER%" -b -P film\storyboard.py -- --scene byg_scene
if exist "film\storyboard_byggefilm\storyboard.html" start "" "film\storyboard_byggefilm\storyboard.html"
goto faerdig

:liv_test
"%BLENDER%" -b -P film\render_film.py -- --liv --kvalitet fuld --fra 1326 --til 1526 --ud film\render_liv_test_fuld --mp4 film\liv_test_fuld.mp4
goto faerdig

:naerbillede
"%BLENDER%" -b -P film\render_film.py -- --naerbillede --kvalitet fuld --ud film\render_naerbillede_fuld --mp4 film\naerbillede_fuld.mp4
goto faerdig

:faerdig
echo.
echo   Færdig. Filmen ligger i mappen "film" (garden_grid_65_....mp4 eller byggefilm_....mp4).
echo   Kom der en fejl ovenfor, så kopier de sidste linjer og send dem til Claude.
echo.
pause
goto :eof

:ingen_blender
echo.
echo   Kunne ikke finde Blender. Installer det fra blender.org (version 4.2 eller nyere)
echo   og kør denne fil igen.
echo.
pause
goto :eof

:forkert_mappe
echo.
echo   Denne fil skal ligge i gg-3d-mappen ved siden af mappen "film".
echo.
pause
