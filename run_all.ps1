$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$taskPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $taskPython)) { throw 'Create .venv and install requirements-lock.txt first.' }
New-Item -ItemType Directory -Path 'output' -Force | Out-Null
& $taskPython -X utf8 run_experiments.py 2>&1 | Tee-Object -FilePath 'output\experiment_run.log'
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $taskPython -X utf8 verify_results.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $taskPython -X utf8 build_report.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
