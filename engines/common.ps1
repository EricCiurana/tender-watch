# Shared by the engine launchers. Dot-source it: . "$PSScriptRoot\..\common.ps1"

$AgentHome = Join-Path $env:LOCALAPPDATA 'tender-watch'
$Python = Join-Path $AgentHome 'venv\Scripts\python.exe'
$AllTools = @('get_profile', 'find_new_tenders', 'record_assessment', 'get_tracking_list', 'save_report')

function Get-Workspace([bool]$Demo) {
    Join-Path $AgentHome $(if ($Demo) { 'workspace-demo' } else { 'workspace' })
}
