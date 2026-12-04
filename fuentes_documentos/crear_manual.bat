@echo off
rem Genera User_Manual.pdf (en la carpeta de la entrega, al lado del .exe) a partir de manual\manual.html
rem con Microsoft Edge (viene con Windows). Las capturas que usa el manual estan en manual\capturas\.
rem --headless: sin abrir ventana. --no-pdf-header-footer: sin fecha ni ruta en los margenes.

set "PDF=%~dp0..\User_Manual.pdf"

rem Edge puede estar instalado en cualquiera de estas dos carpetas
set "EDGE=C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
if not exist "%EDGE%" set "EDGE=C:\Program Files\Microsoft\Edge\Application\msedge.exe"
if not exist "%EDGE%" goto sin_edge

rem Se borra el PDF anterior para saber despues si Edge lo ha creado
if exist "%PDF%" del "%PDF%"

"%EDGE%" --headless --disable-gpu --no-pdf-header-footer --print-to-pdf="%PDF%" "%~dp0manual\manual.html"
if not exist "%PDF%" goto error_pdf

echo.
echo Manual created: %PDF%
pause
exit /b 0

:sin_edge
echo.
echo Microsoft Edge (msedge.exe) was not found in:
echo   C:\Program Files (x86)\Microsoft\Edge\Application\
echo   C:\Program Files\Microsoft\Edge\Application\
echo Install Edge or open manual\manual.html in a browser and print it as PDF.
pause
exit /b 1

:error_pdf
echo.
echo ERROR: Edge did not create User_Manual.pdf.
echo Close any window that has the PDF open and run this file again.
pause
exit /b 1
