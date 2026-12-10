# Remove the mascot's hooks from %USERPROFILE%\.claude\settings.json.
# Saves a timestamped backup first (settings.json.bak-mascotte-<timestamp>); unrelated hooks and settings stay untouched.
# Usage: .\uninstall-hooks.ps1          (or: .\uninstall-hooks.ps1 --settings <other file>)
$ErrorActionPreference = 'Stop'
& python "$PSScriptRoot\hooks_settings.py" uninstall @args
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host 'Restart open Claude Code sessions: hooks are only loaded at startup.'
