# Thiết lập môi trường phát triển trên Windows: tạo venv, cài dependency và chuẩn bị thư mục model.
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

function Invoke-Checked {
    # Chạy một lệnh ngoài PowerShell và dừng setup ngay khi lệnh trả mã lỗi.
    param(
        [string]$FilePath,
        [string[]]$Arguments
    )

    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed ($LASTEXITCODE): $FilePath $($Arguments -join ' ')"
    }
}

function Get-PyprojectDependencies {
    # Đọc dependency thường và dependency dev từ pyproject bằng tomllib của Python.
    param(
        [string]$PythonPath,
        [string]$PyprojectRelativePath
    )

    $pyprojectPath = Join-Path $repoRoot $PyprojectRelativePath
    $dependencies = @(& $PythonPath -c "import sys,tomllib; p=tomllib.load(open(sys.argv[1],'rb')); deps=list(p['project']['dependencies']); deps += p['project'].get('optional-dependencies',{}).get('dev',[]); print(*deps, sep='\n')" $pyprojectPath)
    if ($LASTEXITCODE -ne 0) {
        throw "Could not read dependencies from $PyprojectRelativePath"
    }
    return $dependencies
}

$venvPath = Join-Path $repoRoot ".venv"
$pythonPath = Join-Path $venvPath "Scripts\python.exe"

if (-not (Test-Path $pythonPath)) {
    Write-Host "Creating repository virtual environment..."
    Invoke-Checked "python" @("-m", "venv", $venvPath)
}

Write-Host "Installing API, worker and development dependencies into .venv..."
Invoke-Checked $pythonPath @("-m", "pip", "install", "--upgrade", "pip")
Invoke-Checked $pythonPath @("-m", "pip", "install", "-e", "packages/ai-runtime")

$allDependencies = @()
$allDependencies += Get-PyprojectDependencies $pythonPath "services/api/pyproject.toml"
$allDependencies += Get-PyprojectDependencies $pythonPath "services/worker/pyproject.toml"
$allDependencies = @($allDependencies | Where-Object { $_ } | Sort-Object -Unique)
Invoke-Checked $pythonPath (@("-m", "pip", "install") + $allDependencies)

Write-Host "Creating local model directories..."
New-Item -ItemType Directory -Force -Path (Join-Path $repoRoot "models\asr") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $repoRoot "models\ollama") | Out-Null

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example. Add provider keys only if needed."
}
else {
    Write-Host ".env already exists; leaving it unchanged."
}

Write-Host "Installing frontend workspace dependencies..."
Invoke-Checked "pnpm" @("install", "--frozen-lockfile")

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Warning "ffmpeg is not installed on the host. Docker worker already includes ffmpeg; native media processing needs a host ffmpeg installation."
}

Write-Host "Local environment setup complete."
Write-Host "Python: .\.venv\Scripts\Activate.ps1"
Write-Host "Models: .\models\asr and .\models\ollama"
