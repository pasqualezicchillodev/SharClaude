# Add the mascot's hooks to %USERPROFILE%\.claude\settings.json.
# Saves a timestamped backup first (settings.json.bak-mascotte-<timestamp>); unrelated hooks and settings stay untouched.
# Usage: .\install-hooks.ps1            (or: .\install-hooks.ps1 --settings <other file>)
$ErrorActionPreference = 'Stop'
& python "$PSScriptRoot\hooks_settings.py" install @args
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host 'Restart open Claude Code sessions: hooks are only loaded at startup.'
