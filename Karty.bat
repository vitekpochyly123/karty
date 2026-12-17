@echo off
setlocal
set "APP_DIR=%~dp0"
where /q pythonw && (
    start "" pythonw "%APP_DIR%karty_app.py"
    goto :eof
)
where /q pyw && (
    start "" pyw "%APP_DIR%karty_app.py"
    goto :eof
)
start "" python "%APP_DIR%karty_app.py"
endlocal