$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$Python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Python)) { $Python = (Get-Command python).Source }
$Models = Join-Path $ProjectRoot '.models'
$VoskDir = Join-Path $Models 'vosk-model-small-en-us-0.15'
$PiperDir = Join-Path $Models 'piper'
New-Item -ItemType Directory -Force -Path $Models, $PiperDir | Out-Null

Write-Host 'Installing free local voice packages...'
& $Python -m pip install -r requirements-voice.txt
if ($LASTEXITCODE -ne 0) { throw 'Could not install voice dependencies.' }

if (-not (Test-Path -LiteralPath (Join-Path $VoskDir 'am\final.mdl'))) {
    $Archive = Join-Path $Models 'vosk-model-small-en-us-0.15.zip'
    Write-Host 'Downloading the Vosk English speech-recognition model...'
    Invoke-WebRequest -Uri 'https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip' -OutFile $Archive
    Expand-Archive -LiteralPath $Archive -DestinationPath $Models -Force
    Remove-Item -LiteralPath $Archive -Force
}

if (-not (Test-Path -LiteralPath (Join-Path $PiperDir 'en_US-lessac-medium.onnx'))) {
    Write-Host 'Downloading the Piper neural voice...'
    & $Python -m piper_tts.download_voices --download-dir $PiperDir en_US-lessac-medium
    if ($LASTEXITCODE -ne 0) { throw 'Could not download the Piper voice.' }
}

$Ollama = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
if (-not (Test-Path -LiteralPath $Ollama)) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw 'Install Ollama from https://ollama.com/download/windows, then run this script again.'
    }
    Write-Host 'Installing the official Ollama Windows package...'
    winget install --id Ollama.Ollama --exact --silent --accept-source-agreements --accept-package-agreements
    if ($LASTEXITCODE -ne 0 -and -not (Test-Path -LiteralPath $Ollama)) {
        throw 'Could not install Ollama. Install it from https://ollama.com/download/windows, then rerun this script.'
    }
}
if (-not (Test-Path -LiteralPath $Ollama)) { $Ollama = (Get-Command ollama -ErrorAction Stop).Source }

$Settings = [ordered]@{
    KIRA_VOSK_MODEL = '.models/vosk-model-small-en-us-0.15'
    KIRA_PIPER_MODEL = '.models/piper/en_US-lessac-medium.onnx'
    KIRA_OLLAMA_MODEL = 'qwen3:4b-instruct'
    OLLAMA_HOST = 'http://127.0.0.1:11434'
}
$EnvFile = Join-Path $ProjectRoot '.env'
$Lines = @()
if (Test-Path -LiteralPath $EnvFile) { $Lines = @(Get-Content -LiteralPath $EnvFile) }
foreach ($Key in $Settings.Keys) {
    $Value = $Settings[$Key]
    $Found = $false
    for ($i = 0; $i -lt $Lines.Count; $i++) {
        if ($Lines[$i] -match "^\s*$([regex]::Escape($Key))=") {
            $Lines[$i] = "$Key=$Value"
            $Found = $true
        }
    }
    if (-not $Found) { $Lines += "$Key=$Value" }
}
Set-Content -LiteralPath $EnvFile -Value $Lines -Encoding utf8

try { $null = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/version' -TimeoutSec 2 }
catch {
    Write-Host 'Starting the local Ollama service...'
    Start-Process -FilePath $Ollama -ArgumentList 'serve' -WindowStyle Hidden | Out-Null
    $Ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 1
        try { $null = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/version' -TimeoutSec 2; $Ready = $true; break } catch {}
    }
    if (-not $Ready) { throw 'Ollama did not start on port 11434.' }
}

Write-Host 'Downloading the Qwen 3 4B local chat model (about 2.5 GB)...'
& $Ollama pull qwen3:4b-instruct
if ($LASTEXITCODE -ne 0) { throw 'Could not download the local Qwen model.' }
Write-Host 'KIRA offline speech, neural voice, and chat models are ready.'

