$ErrorActionPreference = "Stop"

Write-Host "=== CyberShield Windows Setup (WSL2) ==="

if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
    throw "WSL2 is required. Install it with: wsl --install"
}

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$wslProjectRoot = (wsl.exe wslpath -a $projectRoot).Trim()
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($wslProjectRoot)) {
    throw "Could not translate the project path for WSL: $projectRoot"
}

# Quote the path for the shell command while preserving spaces in Windows paths.
$quotedRoot = $wslProjectRoot.Replace("'", "'\''")
$command = "cd '$quotedRoot' && chmod +x scripts/setup.sh && ./scripts/setup.sh"

Write-Host "Running the native setup inside WSL: $wslProjectRoot"
wsl.exe bash -lc $command
if ($LASTEXITCODE -ne 0) {
    throw "WSL setup failed with exit code $LASTEXITCODE"
}

Write-Host "Setup complete. Start the stack in WSL with: ./scripts/dev.sh"
