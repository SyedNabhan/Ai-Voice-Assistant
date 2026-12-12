$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$Python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Python)) { $Python = (Get-Command python -ErrorAction Stop).Source }
$Models = Join-Path $ProjectRoot '.models'
$LlmDir = Join-Path $Models 'llm'
$RuntimeDir = Join-Path $Models 'llama.cpp'
$WhisperDir = Join-Path $Models 'whisper-small.en'
$KokoroDir = Join-Path $Models 'kokoro'
$WakeDir = Join-Path $Models 'vosk-model-small-en-us-0.15'
New-Item -ItemType Directory -Force -Path $LlmDir, $RuntimeDir, $WhisperDir, $KokoroDir | Out-Null

Write-Host 'Installing KIRA offline speech packages...'
& $Python -m pip install -r requirements-voice.txt
if ($LASTEXITCODE -ne 0) { throw 'Could not install voice dependencies.' }

if (-not (Test-Path -LiteralPath (Join-Path $WakeDir 'am\final.mdl'))) {
    $WakeZip = Join-Path $Models 'vosk-model-small-en-us-0.15.zip'
    Write-Host 'Downloading the small local Kira wake-word model...'
    & curl.exe -L --fail --retry 3 -o $WakeZip 'https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip'
    if ($LASTEXITCODE -ne 0) { throw 'Could not download the local wake-word model.' }
    Expand-Archive -LiteralPath $WakeZip -DestinationPath $Models -Force
    Remove-Item -LiteralPath $WakeZip -Force
}

$RuntimeExe = Join-Path $RuntimeDir 'llama-server.exe'
if (-not (Test-Path -LiteralPath $RuntimeExe)) {
    $RuntimeZip = Join-Path $RuntimeDir 'llama-vulkan-win64.zip'
    Write-Host 'Downloading the portable llama.cpp Vulkan runtime...'
    & curl.exe -L --fail --retry 3 -o $RuntimeZip 'https://github.com/ggml-org/llama.cpp/releases/download/b13170/llama-b13170-bin-win-vulkan-x64.zip'
    if ($LASTEXITCODE -ne 0) { throw 'Could not download the llama.cpp runtime.' }
    Expand-Archive -LiteralPath $RuntimeZip -DestinationPath $RuntimeDir -Force
}
if (-not (Test-Path -LiteralPath $RuntimeExe)) { throw 'The llama.cpp archive did not contain llama-server.exe.' }

$LlmPath = Join-Path $LlmDir 'Qwen3.5-4B-Q4_K_M.gguf'
if (-not (Test-Path -LiteralPath $LlmPath) -or (Get-Item -LiteralPath $LlmPath).Length -lt 2500000000) {
    Write-Host 'Downloading Qwen3.5 4B, 4-bit quantized (about 2.8 GB)...'
    & curl.exe -L --fail --retry 5 --continue-at - -o $LlmPath 'https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/resolve/main/Qwen3.5-4B-Q4_K_M.gguf'
    if ($LASTEXITCODE -ne 0) { throw 'Could not download the Qwen model.' }
}
$LegacyLlmPath = Join-Path $LlmDir 'Qwen3.5-9B-Q4_K_M.gguf'
if (Test-Path -LiteralPath $LegacyLlmPath) {
    Remove-Item -LiteralPath $LegacyLlmPath -Force
    Write-Host 'Removed the old 9B model to reclaim disk space.'
}

$WhisperModel = Join-Path $WhisperDir 'model.bin'
if (-not (Test-Path -LiteralPath $WhisperModel)) {
    Write-Host 'Downloading the English Whisper small speech model...'
    & $Python -c 'from huggingface_hub import snapshot_download; snapshot_download("Systran/faster-whisper-small.en", local_dir=".models/whisper-small.en")'
    if ($LASTEXITCODE -ne 0) { throw 'Could not download the Whisper model.' }
}

if (-not (Test-Path -LiteralPath (Join-Path $KokoroDir 'kokoro-v1.0.onnx'))) {
    Write-Host 'Downloading Kokoro natural speech model...'
    & curl.exe -L --fail --retry 3 -o (Join-Path $KokoroDir 'kokoro-v1.0.onnx') 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/kokoro-v1.0.onnx'
    if ($LASTEXITCODE -ne 0) { throw 'Could not download the Kokoro voice model.' }
}
if (-not (Test-Path -LiteralPath (Join-Path $KokoroDir 'voices-v1.0.bin'))) {
    & curl.exe -L --fail --retry 3 -o (Join-Path $KokoroDir 'voices-v1.0.bin') 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/voices-v1.0.bin'
    if ($LASTEXITCODE -ne 0) { throw 'Could not download the Kokoro voice data.' }
}
if (-not (Test-Path -LiteralPath '.models\piper\en_US-lessac-medium.onnx')) {
    New-Item -ItemType Directory -Force -Path '.models\piper' | Out-Null
    & $Python -m piper_tts.download_voices --download-dir '.models\piper' en_US-lessac-medium
    if ($LASTEXITCODE -ne 0) { throw 'Could not download the fallback Piper voice.' }
}

$Settings = [ordered]@{
    KIRA_LLM_MODEL_PATH = '.models/llm/Qwen3.5-4B-Q4_K_M.gguf'
    KIRA_LLAMA_SERVER = '.models/llama.cpp/llama-server.exe'
    KIRA_GPU_LAYERS = '99'
    KIRA_CONTEXT_TOKENS = '16384'
    KIRA_LLM_HOST = 'http://127.0.0.1:11435'
    KIRA_WHISPER_MODEL = '.models/whisper-small.en'
    KIRA_KOKORO_MODEL = '.models/kokoro/kokoro-v1.0.onnx'
    KIRA_KOKORO_VOICES = '.models/kokoro/voices-v1.0.bin'
    KIRA_TTS_VOICE = 'af_sarah'
    KIRA_TTS_SPEED = '1.05'
    KIRA_PIPER_MODEL = '.models/piper/en_US-lessac-medium.onnx'
    KIRA_WAKE_WORD = '1'
    KIRA_WAKE_MODEL = '.models/vosk-model-small-en-us-0.15'
    KIRA_VAD_THRESHOLD = '280'
    KIRA_SILENCE_MS = '750'
    KIRA_MAX_UTTERANCE_SECONDS = '18'
    KIRA_WAKE_ARM_SECONDS = '8'
    KIRA_WARM_MODELS = '1'
    KIRA_MAX_RESPONSE_TOKENS = '384'
}
$EnvFile = Join-Path $ProjectRoot '.env'
$Lines = @()
if (Test-Path -LiteralPath $EnvFile) { $Lines = @(Get-Content -LiteralPath $EnvFile | Where-Object { $_ -notmatch '^\s*(KIRA_VOSK_MODEL|KIRA_OLLAMA_MODEL|OLLAMA_HOST)=' }) }
foreach ($Key in $Settings.Keys) {
    $Value = $Settings[$Key]
    $Found = $false
    for ($i = 0; $i -lt $Lines.Count; $i++) {
        if ($Lines[$i] -match "^\s*$([regex]::Escape($Key))=") { $Lines[$i] = "$Key=$Value"; $Found = $true }
    }
    if (-not $Found) { $Lines += "$Key=$Value" }
}
$CloudSettings = [ordered]@{
    KIRA_LLM_PROVIDER = 'local'
    KIRA_GROQ_API_KEY = ''
    KIRA_GROQ_MODEL = 'openai/gpt-oss-120b'
    KIRA_GROQ_BASE_URL = 'https://api.groq.com/openai/v1'
    KIRA_GROQ_MAX_COMPLETION_TOKENS = '1024'
}
foreach ($Key in $CloudSettings.Keys) {
    if (-not ($Lines | Where-Object { $_ -match "^\s*$([regex]::Escape($Key))=" })) {
        $Lines += "$Key=$($CloudSettings[$Key])"
    }
}
Set-Content -LiteralPath $EnvFile -Value $Lines -Encoding utf8
Write-Host 'KIRA local AI, wake-word listening, speech recognition, and Kokoro voice are ready. Online chat is optional; no API key or Ollama is needed for local mode.'
