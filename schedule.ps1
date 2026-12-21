<#
.SYNOPSIS
    Registers (or removes) the daily Tender Watch scheduled task.
.DESCRIPTION
    Run it in a normal PowerShell (no administrator needed), signed in as the
    Windows user who uses the agent. The task runs as that user every day at the
    given time; if the computer is off or you are signed out then, it runs as
    soon as you sign in again.
    For Claude Code, save a long-lived token first: engines\claude\set-token.ps1
.EXAMPLE
    .\schedule.ps1                     # Claude Code, every day at 09:00
.EXAMPLE
    .\schedule.ps1 -At 08:15 -Engine antigravity
.EXAMPLE
    .\schedule.ps1 -Remove
#>
[CmdletBinding()]
param(
    [ValidateSet('claude', 'antigravity')]
    [string]$Engine = 'claude',

    [ValidatePattern('^([01]\d|2[0-3]):[0-5]\d$')]
    [string]$At = '09:00',

    [switch]$Remove
)
$ErrorActionPreference = 'Stop'

$TaskName = 'Tender Watch'

if ($Remove) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Removed the scheduled task '$TaskName'."
    return
}

$AgentHome = Join-Path $env:LOCALAPPDATA 'tender-watch'
if (-not (Test-Path (Join-Path $AgentHome 'workspace'))) { throw 'Tender Watch is not installed. Run install.ps1 first.' }

$command = @{ claude = 'claude'; antigravity = 'agy' }[$Engine]
$exe = Get-Command $command -ErrorAction SilentlyContinue
if (-not $exe) { throw "$command is not installed or not on PATH." }

if ($Engine -eq 'claude' -and -not (Test-Path (Join-Path $AgentHome 'secrets\claude-oauth-token.dpapi'))) {
    Write-Warning ('No long-lived Claude token saved: the daily run will fail once your sign-in expires. ' +
                   'Run engines\claude\set-token.ps1 (or engines\claude\set-token.ps1 -FromWinUpdateGuardian).')
}

$daily = Join-Path $PSScriptRoot 'engines\daily.ps1'
$arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$daily`" -Engine $Engine " +
             "-ExtraPath `"$(Split-Path $exe.Source)`""

$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arguments -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -Daily -At $At
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1) -MultipleInstances IgnoreNew
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
    -Principal $principal -Force `
    -Description 'Looks for public tenders that fit your company profile with Tender Watch.' | Out-Null

Write-Host "Scheduled '$TaskName' for $user, every day at $At, with $Engine."
Write-Host "Try it now:  Start-ScheduledTask -TaskName '$TaskName'"
