# Install the locked Python environment and verify a fresh checkout.
$ErrorActionPreference = 'Stop'
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw 'Install uv first: https://docs.astral.sh/uv/getting-started/installation/'
}

Push-Location (Join-Path $PSScriptRoot '..')
try {
    uv sync --locked
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    uv run --locked vtrim doctor
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    uv run --locked python scripts/check.py
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
