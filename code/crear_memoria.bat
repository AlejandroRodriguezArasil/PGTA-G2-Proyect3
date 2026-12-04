@echo off
rem Genera memoria\Report.pdf a partir de memoria\memoria.html con Microsoft Edge (viene con Windows),
rem y el diagrama de flujo del software (flujo\software_flow.html) en report\Software_flow_P3.pdf.
rem Las figuras que usa la memoria estan en memoria\figuras\.
rem --headless: sin abrir ventana. --no-pdf-header-footer: sin fecha ni ruta en los margenes.
rem Para la entrega, el PDF se copia tambien a la carpeta report de encima de code.

rem Edge puede estar instalado en cualquiera de estas dos carpetas
set "EDGE=C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
if not exist "%EDGE%" set "EDGE=C:\Program Files\Microsoft\Edge\Application\msedge.exe"
if not exist "%EDGE%" goto sin_edge

rem Se borra el PDF anterior para saber despues si Edge lo ha creado
if exist "%~dp0memoria\Report.pdf" del "%~dp0memoria\Report.pdf"

"%EDGE%" --headless --disable-gpu --no-pdf-header-footer --print-to-pdf="%~dp0memoria\Report.pdf" "%~dp0memoria\memoria.html"
if not exist "%~dp0memoria\Report.pdf" goto error_pdf

if not exist "%~dp0..\report" mkdir "%~dp0..\report"
copy /y "%~dp0memoria\Report.pdf" "%~dp0..\report\Report.pdf" >nul

rem Diagrama de flujo del software (una pagina A4 apaisada)
if exist "%~dp0..\report\Software_flow_P3.pdf" del "%~dp0..\report\Software_flow_P3.pdf"
"%EDGE%" --headless --disable-gpu --no-pdf-header-footer --print-to-pdf="%~dp0..\report\Software_flow_P3.pdf" "%~dp0flujo\software_flow.html"
if not exist "%~dp0..\report\Software_flow_P3.pdf" goto error_pdf

echo.
echo Report created: %~dp0memoria\Report.pdf
echo Copy in the delivery folder: %~dp0..\report\Report.pdf
echo Software flow: %~dp0..\report\Software_flow_P3.pdf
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
echo ERROR: Edge did not create the PDF (Report.pdf or Software_flow_P3.pdf).
echo Close any window that has the PDF open and run this file again.
pause
exit /b 1
