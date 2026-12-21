<#
.SYNOPSIS
    The daily run, as started by the scheduled task (see schedule.ps1).
.DESCRIPTION
    Runs a tender review for each profile in daily_profiles (settings.yaml)
    with the chosen engine, keeps the output in logs\run-<date>.log, and shows
    one Windows notification per profile: the agent's summary (click to open the
    report), or a warning if the review failed.
#>
[CmdletBinding()]
param(
    [ValidateSet('claude', 'antigravity')]
    [string]$Engine = 'claude',

    # Folder of the engine's executable: the scheduled task may get a shorter PATH.
    [string]$ExtraPath = ''
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')

if ($ExtraPath) { $env:PATH = "$ExtraPath;$env:PATH" }

$LogDir = Join-Path $AgentHome 'logs'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Log = Join-Path $LogDir ('run-{0:yyyy-MM-dd}.log' -f (Get-Date))
$RunScript = Join-Path $PSScriptRoot "$Engine\run.ps1"

# The CLIs write UTF-8; without this, Windows PowerShell 5.1 decodes them with the old console code page.
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$Language = 'es'
try { $Language = (& $Python -c "from tender_watch.config import load_settings; print(load_settings()['report_language'])").Trim() } catch { }
$Texts = @{
    es = @{ done = 'Informe listo.'; failed = 'La revisión de hoy ha fallado. Pulsa para abrir el registro.' }
    en = @{ done = 'Report ready.'; failed = "Today's review failed. Click to open the log." }
}
$T = if ($Texts.ContainsKey($Language)) { $Texts[$Language] } else { $Texts['en'] }

function Show-Toast([string]$Title, [string]$Message, [string]$Target) {
    try {
        [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
        [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
        $uri = [Security.SecurityElement]::Escape(([Uri]$Target).AbsoluteUri)
        $safeTitle = [Security.SecurityElement]::Escape($Title)
        $text = [Security.SecurityElement]::Escape($Message)
        $xml = New-Object Windows.Data.Xml.Dom.XmlDocument
        $xml.LoadXml(
            "<toast activationType=`"protocol`" launch=`"$uri`"><visual><binding template=`"ToastGeneric`">" +
            "<text>$safeTitle</text><text>$text</text></binding></visual></toast>")
        $appId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
        $toast = New-Object Windows.UI.Notifications.ToastNotification $xml
        [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast)
    }
    catch {
        "Could not show the notification: $($_.Exception.Message)" | Out-File $Log -Append -Encoding utf8
    }
}

# Every profile in daily_profiles, one after the other (Claude Code only; other
# engines run the default profile).
$Profiles = @('')
if ($Engine -eq 'claude') {
    try {
        $names = (& $Python -m tender_watch.check --daily-profiles | Out-String).Trim()
        if ($names) { $Profiles = @($names -split '\s+') }
    } catch { }
}

$ExitCode = 0
foreach ($ProfileName in $Profiles) {
    $Start = Get-Date
    $label = if ($ProfileName) { $ProfileName } else { 'default profile' }
    "=== $(Get-Date -Format s) daily run, engine: $Engine, profile: $label" | Out-File $Log -Append -Encoding utf8
    $runArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $RunScript)
    if ($ProfileName) { $runArgs += @('-Profile', $ProfileName) }
    $ErrorActionPreference = 'Continue'  # the engine's messages on stderr must not abort this script
    # ToString(): log stderr lines as plain text, not as PowerShell error records.
    & powershell.exe @runArgs 2>&1 | ForEach-Object { $_.ToString() } | Out-File $Log -Append -Encoding utf8
    $code = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    "=== $(Get-Date -Format s) finished, exit code $code" | Out-File $Log -Append -Encoding utf8
    if ($code -ne 0) { $ExitCode = $code }

    # Did this run save a report?
    $LastRun = $null
    $LastRunFile = Join-Path $AgentHome 'last_run.json'
    if (Test-Path $LastRunFile) {
        $candidate = [IO.File]::ReadAllText($LastRunFile) | ConvertFrom-Json
        if ([datetime]$candidate.time -ge $Start.AddSeconds(-5) -and -not $candidate.demo) { $LastRun = $candidate }
    }
    $title = if ($ProfileName) { "Tender Watch · $ProfileName" } else { 'Tender Watch' }
    if ($LastRun) {
        $message = if ($LastRun.summary) { $LastRun.summary } else { $T.done }
        Show-Toast $title $message $LastRun.report
    }
    else {
        Show-Toast $title $T.failed $Log
    }
}

exit $ExitCode
