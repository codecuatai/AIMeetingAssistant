$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

function Invoke-Checked {
    param(
        [string]$FilePath,
        [string[]]$Arguments
    )

    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed ($LASTEXITCODE): $FilePath $($Arguments -join ' ')"
    }
}

function Install-ServiceEnvironment {
    param(
        [string]$ServiceName,
        [string]$VenvRelativePath,
        [string]$PyprojectRelativePath
    )

    $venvPath = Join-Path $repoRoot $VenvRelativePath
    $pythonPath = Join-Path $venvPath "Scripts\python.exe"
    $pyprojectPath = Join-Path $repoRoot $PyprojectRelativePath

    if (-not (Test-Path $pythonPath)) {
        Write-Host "Creating $ServiceName virtual environment..."
        Invoke-Checked "python" @("-m", "venv", $venvPath)
    }

    Write-Host "Installing $ServiceName dependencies..."
    Invoke-Checked $pythonPath @("-m", "pip", "install", "--upgrade", "pip")

    $runtimeDependencies = @(& $pythonPath -c "import sys,tomllib; p=tomllib.load(open(sys.argv[1],'rb')); print(*p['project']['dependencies'], sep='\n')" $pyprojectPath)
    $devDependencies = @(& $pythonPath -c "import sys,tomllib; p=tomllib.load(open(sys.argv[1],'rb')); print(*p['project'].get('optional-dependencies',{}).get('dev',[]), sep='\n')" $pyprojectPath)
    if ($LASTEXITCODE -ne 0) {
        throw "Could not read dependencies from $PyprojectRelativePath"
    }

    Invoke-Checked $pythonPath (@("-m", "pip", "install") + $runtimeDependencies + $devDependencies)
}

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example. Add provider keys only if needed."
}
else {
    Write-Host ".env already exists; leaving it unchanged."
}

Install-ServiceEnvironment "API" "services/api/.venv" "services/api/pyproject.toml"
Install-ServiceEnvironment "worker" "services/worker/.venv" "services/worker/pyproject.toml"

Write-Host "Installing frontend workspace dependencies..."
Invoke-Checked "pnpm" @("install", "--frozen-lockfile")

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Warning "ffmpeg is not installed on the host. Docker worker already includes ffmpeg; native media processing needs a host ffmpeg installation."
}

Write-Host "Local environment setup complete."
Write-Host "API:    .\services\api\.venv\Scripts\Activate.ps1"
Write-Host "Worker: .\services\worker\.venv\Scripts\Activate.ps1"
