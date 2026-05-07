#!/usr/bin/env pwsh
# setup-proxy.ps1 — Configura proxy com autenticação interativa

param(
    [string]$ProxyHost = "proxy.empresa.com",
    [int]$ProxyPort = 8080
)

$proxyUri = "http://${ProxyHost}:${ProxyPort}"

Write-Host "Configurando proxy: $proxyUri" -ForegroundColor Cyan
Write-Host ""

# Solicitar credenciais interativamente
$cred = Get-Credential -Message "Credenciais do proxy ($proxyUri)"

if (-not $cred) {
    Write-Host "Cancelado pelo usuario." -ForegroundColor Yellow
    return
}

# Configurar WebProxy (.NET legado)
$proxy = New-Object System.Net.WebProxy($proxyUri, $true)
$proxy.Credentials = $cred.GetNetworkCredential()
[System.Net.WebRequest]::DefaultWebProxy = $proxy

# Configurar HttpClient (.NET moderno — usado pelo PowerShell 7+)
[System.Net.Http.HttpClient]::DefaultProxy = $proxy

# Variáveis de ambiente (para ferramentas externas como curl, git, etc.)
$user = [uri]::EscapeDataString($cred.UserName)
$pass = [uri]::EscapeDataString($cred.GetNetworkCredential().Password)
$env:HTTP_PROXY = "http://${user}:${pass}@${ProxyHost}:${ProxyPort}"
$env:HTTPS_PROXY = $env:HTTP_PROXY
$env:NO_PROXY = "localhost,127.0.0.1"

Write-Host ""
Write-Host "Proxy configurado. Testando conectividade..." -ForegroundColor Cyan

try {
    $response = Invoke-WebRequest -Uri "https://www.powershellgallery.com" -TimeoutSec 15 -UseBasicParsing
    Write-Host "Conectividade OK (HTTP $($response.StatusCode))" -ForegroundColor Green
}
catch {
    Write-Host "Falha na conexao: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host ""
    Write-Host "Verifique:" -ForegroundColor Yellow
    Write-Host "  - Usuario e senha estao corretos"
    Write-Host "  - O endereco do proxy ($proxyUri) esta correto"
    Write-Host "  - Tente com dominio: DOMINIO\usuario"
}
