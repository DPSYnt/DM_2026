param([string]$InputPath, [string]$OutputPath)
$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
$taskPython = Join-Path $taskRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $taskPython)) { $taskPython = 'python' }
$taskArguments = @('-X', 'utf8', (Join-Path $PSScriptRoot 'export_contribution_pdf.py'))
if ($InputPath) { $taskArguments += @('--input', $InputPath) }
if ($OutputPath) { $taskArguments += @('--output', $OutputPath) }
& $taskPython @taskArguments
exit $LASTEXITCODE
