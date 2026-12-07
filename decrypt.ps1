# Quick decryption helper for Marg API responses (PowerShell)
# Usage: .\decrypt.ps1 "encrypted_response"

param(
    [Parameter(Mandatory=$true)]
    [string]$EncryptedResponse
)

$Key = "CJ4IJ1O85Q7Y"

if ([string]::IsNullOrWhiteSpace($EncryptedResponse)) {
    Write-Host "Usage: .\decrypt.ps1 'encrypted_base64_response'" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "The decryption key CJ4IJ1O85Q7Y is already configured."
    Write-Host "Just paste the response from Postman as the first argument."
    Write-Host ""
    Write-Host "Example:" -ForegroundColor Cyan
    Write-Host "  .\decrypt.ps1 'Huy7X7t6Wh20ILOL+yeIJ...'"
    exit 1
}

Write-Host "Decrypting Marg API response..." -ForegroundColor Cyan
Write-Host "Using key: $Key" -ForegroundColor Gray
Write-Host ""

python decrypt_marg_response.py $EncryptedResponse $Key

if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "ERROR: Decryption failed. Check if pycryptodome is installed:" -ForegroundColor Red
    Write-Host "  pip install pycryptodome" -ForegroundColor Yellow
}
