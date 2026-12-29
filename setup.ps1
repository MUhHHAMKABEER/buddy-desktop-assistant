# One-time setup on Windows: Python packages and the small offline model that hears the name.
# Needs uv (https://docs.astral.sh/uv/). Run:  powershell -ExecutionPolicy Bypass -File setup.ps1
$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot\voice-assistant"
uv sync
$model = "vosk-model-small-en-us-0.15"
if (-not (Test-Path "models\$model")) {
    New-Item -ItemType Directory -Force models | Out-Null
    Invoke-WebRequest "https://alphacephei.com/vosk/models/$model.zip" -OutFile "models\$model.zip"
    Expand-Archive "models\$model.zip" -DestinationPath models
    Remove-Item "models\$model.zip"
}
if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env" }
Write-Host "Done. Put your free Groq key in voice-assistant\.env (optional), then double-click 'Start Buddy.cmd'."
