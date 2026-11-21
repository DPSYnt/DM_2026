param(
    [ValidateSet('train','test')][string]$Split = 'train',
    [ValidateSet('baseline','improved')][string]$Mode = 'improved',
    [int]$Limit = 2
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$taskPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $taskPython)) { throw 'Create the project Python environment first.' }
try { $taskVersion = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/version' -TimeoutSec 5 } catch {
    $taskOllama = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
    if (-not (Test-Path -LiteralPath $taskOllama)) { throw 'Install Ollama or start its service before running this script.' }
    $taskLogDirectory = Join-Path $PSScriptRoot 'output\financeqa\ollama'
    New-Item -ItemType Directory -Path $taskLogDirectory -Force | Out-Null
    Start-Process -FilePath $taskOllama -ArgumentList 'serve' -WindowStyle Hidden -RedirectStandardOutput (Join-Path $taskLogDirectory 'server.stdout.log') -RedirectStandardError (Join-Path $taskLogDirectory 'server.stderr.log') | Out-Null
    for ($taskAttempt=0; $taskAttempt -lt 30; $taskAttempt++) {
        try { $taskVersion = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/version' -TimeoutSec 2; break } catch { Start-Sleep -Seconds 1 }
    }
    if (-not $taskVersion) { throw 'Ollama did not become ready. Check output/financeqa/ollama/server.stderr.log.' }
}
Write-Output ('Ollama ' + $taskVersion.version + ': using finance_agent/local_model.json')
if ($Split -eq 'test' -and $Limit -ne 0) { throw 'Formal test requires -Limit 0 and a frozen configuration.' }
$taskArguments = @('-X','utf8','-m','finance_agent.agent','run','--split',$Split,'--mode',$Mode,'--config','finance_agent/local_model.json')
if ($Limit -gt 0) { $taskArguments += @('--limit',[string]$Limit) }
& $taskPython @taskArguments
exit $LASTEXITCODE
