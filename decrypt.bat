@echo off
REM Quick decryption helper for Marg API responses
REM Usage: decrypt.bat "encrypted_response"

if "%~1"=="" (
    echo Usage: decrypt.bat "encrypted_base64_response"
    echo.
    echo The decryption key CJ4IJ1O85Q7Y is already configured.
    echo Just paste the response from Postman as the first argument.
    echo.
    echo Example:
    echo   decrypt.bat "Huy7X7t6Wh20ILOL+yeIJ..."
    exit /b 1
)

python decrypt_marg_response.py "%~1" "CJ4IJ1O85Q7Y"
