# Dental AI — Ollama model setup (Phase 0)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

Write-Host "Dental AI model setup" -ForegroundColor Cyan

if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Error "Ollama is not installed. Download from https://ollama.com/download"
}

$modelfile = Join-Path $Root "dental_ai\system_prompt\dental_assistant_ko.modelfile"
if (-not (Test-Path $modelfile)) {
    Write-Error "Modelfile not found: $modelfile"
}

Write-Host "Creating dental_assistant_ko from modelfile..."
ollama create dental_assistant_ko -f $modelfile

Write-Host "Running environment verification..."
python (Join-Path $Root "scripts\verify_environment.py")

Write-Host "Done." -ForegroundColor Green
