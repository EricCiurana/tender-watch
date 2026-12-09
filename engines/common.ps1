# Shared by the engine launchers. Dot-source it: . "$PSScriptRoot\..\common.ps1"

$AgentHome = Join-Path $env:LOCALAPPDATA 'tender-watch'
$Python = Join-Path $AgentHome 'venv\Scripts\python.exe'
$AllTools = @('get_profile', 'find_new_tenders', 'record_assessment', 'get_tracking_list', 'save_report')

function Get-Workspace([bool]$Demo) {
    Join-Path $AgentHome $(if ($Demo) { 'workspace-demo' } else { 'workspace' })
}

# The demo is a fixed snapshot: each demo run starts from scratch.
function Reset-Demo {
    & $Python -m tender_watch.demo_reset
    if ($LASTEXITCODE -ne 0) { throw 'Could not reset the demo.' }
}
