@echo off
rem Genera la memoria (report\Report_P3_PGTA_G02.pdf) a partir de memoria\memoria.html, el diagrama de flujo del
rem software (report\Software_flow_P3.pdf) a partir de flujo\software_flow.html y la planificacion
rem (report\Planning.pdf) a partir de planning\planning.html, con Microsoft Edge (viene con Windows).
rem Las figuras que usa la memoria estan en memoria\figuras\.
rem --headless: sin abrir ventana. --no-pdf-header-footer: sin fecha ni ruta en los margenes.

set "REPORT=%~dp0..\report"
if not exist "%REPORT%" mkdir "%REPORT%"

rem Edge puede estar instalado en cualquiera de estas dos carpetas
set "EDGE=C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
if not exist "%EDGE%" set "EDGE=C:\Program Files\Microsoft\Edge\Application\msedge.exe"
if not exist "%EDGE%" goto sin_edge

rem Memoria. Se borra el PDF anterior para saber despues si Edge lo ha creado
if exist "%REPORT%\Report_P3_PGTA_G02.pdf" del "%REPORT%\Report_P3_PGTA_G02.pdf"
"%EDGE%" --headless --disable-gpu --no-pdf-header-footer --print-to-pdf="%REPORT%\Report_P3_PGTA_G02.pdf" "%~dp0memoria\memoria.html"
if not exist "%REPORT%\Report_P3_PGTA_G02.pdf" goto error_pdf

rem Diagrama de flujo del software (una pagina A4 apaisada)
if exist "%REPORT%\Software_flow_P3.pdf" del "%REPORT%\Software_flow_P3.pdf"
"%EDGE%" --headless --disable-gpu --no-pdf-header-footer --print-to-pdf="%REPORT%\Software_flow_P3.pdf" "%~dp0flujo\software_flow.html"
if not exist "%REPORT%\Software_flow_P3.pdf" goto error_pdf

rem Planificacion del proyecto (tres paginas A4)
if exist "%REPORT%\Planning.pdf" del "%REPORT%\Planning.pdf"
"%EDGE%" --headless --disable-gpu --no-pdf-header-footer --print-to-pdf="%REPORT%\Planning.pdf" "%~dp0planning\planning.html"
if not exist "%REPORT%\Planning.pdf" goto error_pdf

echo.
echo Report created: %REPORT%\Report_P3_PGTA_G02.pdf
echo Software flow: %REPORT%\Software_flow_P3.pdf
echo Planning: %REPORT%\Planning.pdf
pause
exit /b 0

:sin_edge
echo.
echo Microsoft Edge (msedge.exe) was not found in:
echo   C:\Program Files (x86)\Microsoft\Edge\Application\
echo   C:\Program Files\Microsoft\Edge\Application\
echo Install Edge or open memoria\memoria.html in a browser and print it as PDF.
pause
exit /b 1

:error_pdf
echo.
echo ERROR: Edge did not create the PDF (Report_P3_PGTA_G02.pdf, Software_flow_P3.pdf or Planning.pdf).
echo Close any window that has the PDF open and run this file again.
pause
exit /b 1
