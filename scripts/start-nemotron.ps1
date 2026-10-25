param([int]$Port = 8765)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$exe = Join-Path $env:LOCALAPPDATA 'Programs\NeMoSpeech\bin\nemo-speech.exe'
$model = Join-Path $root 'models\diarization\nemotron-3\Nemotron-3-Diarization.q8_0.gguf'
$envFile = Join-Path $root '.env'
if (-not (Test-Path -LiteralPath $exe)) { throw 'NeMo-Speech.cpp is not installed. See docs/tutorial-chay-asr-cho-nguoi-moi.md.' }
if (-not (Test-Path -LiteralPath $model)) { throw "Missing model: $model" }
if (-not (Test-Path -LiteralPath $envFile)) { throw 'Missing .env file' }
$keyLine = Get-Content -LiteralPath $envFile | Where-Object { $_ -match '^DIARIZATION_LOCAL_API_KEY=' } | Select-Object -First 1
if (-not $keyLine) { throw 'Set DIARIZATION_LOCAL_API_KEY in .env first' }
$env:NEMO_SPEECH_HTTP_API_KEY = $keyLine.Substring('DIARIZATION_LOCAL_API_KEY='.Length).Trim().Trim('"').Trim("'")
if (-not $env:NEMO_SPEECH_HTTP_API_KEY) { throw 'DIARIZATION_LOCAL_API_KEY must not be empty' }

$ready = $null
try { $ready = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/ready" -TimeoutSec 2 } catch {}
if ($ready) {
    if ('diarization' -notin $ready.capabilities) { throw "Port $Port has a server without diarization" }
    try {
        Invoke-RestMethod -Uri "http://127.0.0.1:$Port/v1/models" -Headers @{ Authorization = "Bearer $env:NEMO_SPEECH_HTTP_API_KEY" } -TimeoutSec 2 | Out-Null
    } catch { throw "Port $Port already has a server with a different API key" }
    Write-Host "Nemotron server already responds on port $Port."
    return
}

$logDir = Join-Path $root 'models\diarization\nemotron-3'
$process = Start-Process -FilePath $exe -ArgumentList @('serve', '--diar-model', "`"$model`"", '--host', '0.0.0.0', '--port', "$Port", '--read-timeout', '3600', '--write-timeout', '3600', '--no-ui') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logDir 'server.out.log') -RedirectStandardError (Join-Path $logDir 'server.err.log')
for ($attempt = 0; $attempt -lt 60; $attempt++) {
    if ($process.HasExited) { throw "Nemotron server exited. See $logDir\server.err.log" }
    Start-Sleep -Seconds 1
    try {
        $ready = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/ready" -TimeoutSec 2
        Write-Host "Nemotron ready on port $Port (PID $($process.Id))."
        return
    } catch {}
}
throw "Nemotron did not become ready. See $logDir\server.err.log"
