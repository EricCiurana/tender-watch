<#
.SYNOPSIS
    Installs Tender Watch for the current user.
.DESCRIPTION
    Safe to run again after updating the code: it refreshes the package, the
    agent's instructions and the example profile, and never touches your
    settings.yaml or your own profiles.
    Everything goes to %LOCALAPPDATA%\tender-watch. No administrator rights needed.
#>
[CmdletBinding()]
param(
    # Python version for the py launcher, e.g. '3' (newest) or '3.13'.
    [string]$PythonVersion = '3'
)
$ErrorActionPreference = 'Stop'

function Test-Python([string[]]$Command) {
    try {
        $exe = $Command[0]
        $rest = @($Command | Select-Object -Skip 1)
        & $exe @rest -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    }
    catch {
        return $false
    }
}

function Write-Text([string]$Path, [string]$Text) {
    New-Item -ItemType Directory -Force -Path (Split-Path $Path) | Out-Null
    [IO.File]::WriteAllText($Path, $Text, (New-Object System.Text.UTF8Encoding $false))
}

$Repo      = $PSScriptRoot
$AgentHome = Join-Path $env:LOCALAPPDATA 'tender-watch'
$Venv      = Join-Path $AgentHome 'venv'
$Python    = Join-Path $Venv 'Scripts\python.exe'
New-Item -ItemType Directory -Force -Path $AgentHome | Out-Null

# 1. Python environment, private to the agent
if (-not (Test-Path $Python)) {
    $found = $null
    foreach ($candidate in @(@('py', "-$PythonVersion"), @('python'))) {
        if (Test-Python $candidate) { $found = $candidate; break }
    }
    if (-not $found) {
        throw ('Python 3.11 or later was not found. Install it with "winget install 9NQ7512CXL7T", ' +
               'open a NEW PowerShell window and run install.ps1 again.')
    }
    Write-Host "Creating the Python environment with: $($found -join ' ')"
    $exe = $found[0]
    $rest = @($found | Select-Object -Skip 1)
    & $exe @rest -m venv $Venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python environment.' }
}
Write-Host 'Installing the package...'
& $Python -m pip install --quiet --disable-pip-version-check -e $Repo
if ($LASTEXITCODE -ne 0) { throw 'Could not install the package.' }

# 2. Settings and profiles: settings.yaml is created once; the example profile is refreshed.
$Settings = Join-Path $AgentHome 'settings.yaml'
if (-not (Test-Path $Settings)) {
    Copy-Item (Join-Path $Repo 'src\tender_watch\defaults.yaml') $Settings
    Write-Host "Created $Settings"
}
$Profiles = Join-Path $AgentHome 'profiles'
New-Item -ItemType Directory -Force -Path $Profiles | Out-Null
Copy-Item (Join-Path $Repo 'profiles\example.yaml') (Join-Path $Profiles 'example.yaml') -Force

# 3. Workspaces, one for real runs and one for the demo, configured for each CLI
$Tools = @('get_profile', 'find_new_tenders', 'record_assessment', 'get_tracking_list', 'save_report')

function Write-Workspace([string]$Dir, [bool]$Demo) {
    New-Item -ItemType Directory -Force -Path $Dir | Out-Null
    Copy-Item (Join-Path $Repo 'runtime\AGENTS.md') (Join-Path $Dir 'AGENTS.md') -Force
    Write-Text (Join-Path $Dir 'CLAUDE.md') "@AGENTS.md`n"

    $server = [ordered]@{ command = $Python; args = @('-m', 'tender_watch.server') }
    if ($Demo) { $server['env'] = [ordered]@{ TW_DEMO = '1' } }

    $claude = [ordered]@{ mcpServers = [ordered]@{ tenders = $server } }
    Write-Text (Join-Path $Dir 'mcp.json') ($claude | ConvertTo-Json -Depth 6)

    $agyServer = [ordered]@{}
    foreach ($key in $server.Keys) { $agyServer[$key] = $server[$key] }
    $agyServer['enabledTools'] = $Tools
    $agy = [ordered]@{ mcpServers = [ordered]@{ tenders = $agyServer } }
    Write-Text (Join-Path $Dir '.agents\mcp_config.json') ($agy | ConvertTo-Json -Depth 6)
}
Write-Workspace (Join-Path $AgentHome 'workspace') $false
Write-Workspace (Join-Path $AgentHome 'workspace-demo') $true

# Antigravity only uses MCP tools its permission rules allow: allow this server, nothing else.
$AgySettings = Join-Path $env:USERPROFILE '.gemini\antigravity-cli\settings.json'
$AgyRule = 'mcp(tenders/*)'
if (Get-Command agy -ErrorAction SilentlyContinue) {
    try {
        # Not $settings: PowerShell variable names ignore case, and $Settings is our own file.
        $raw = if (Test-Path $AgySettings) { [IO.File]::ReadAllText($AgySettings) } else { '' }
        $agyConfig = if ($raw.Trim()) { $raw | ConvertFrom-Json } else { New-Object PSObject }
        if (-not $agyConfig.PSObject.Properties['permissions']) {
            $agyConfig | Add-Member -NotePropertyName permissions -NotePropertyValue (New-Object PSObject)
        }
        if (-not $agyConfig.permissions.PSObject.Properties['allow']) {
            $agyConfig.permissions | Add-Member -NotePropertyName allow -NotePropertyValue @()
        }
        if (@($agyConfig.permissions.allow) -notcontains $AgyRule) {
            if (Test-Path $AgySettings) { Copy-Item $AgySettings "$AgySettings.bak" -Force }
            $agyConfig.permissions.allow = @($agyConfig.permissions.allow) + $AgyRule
            Write-Text $AgySettings ($agyConfig | ConvertTo-Json -Depth 20)
            Write-Host "Antigravity: added the rule $AgyRule to $AgySettings (backup: settings.json.bak)"
        }
    }
    catch {
        Write-Warning "Could not update $AgySettings. To use Antigravity, add `"$AgyRule`" to permissions.allow."
    }
}

# A module, not python -c: Windows PowerShell 5.1 strips double quotes from native arguments.
& $Python -m tender_watch.check
if ($LASTEXITCODE -ne 0) { throw "Fix the error above in $Settings or in your profile, then run install.ps1 again." }

Write-Host ''
Write-Host "Tender Watch installed in $AgentHome"
Write-Host 'Try the demo:  powershell -ExecutionPolicy Bypass -File .\engines\claude\run.ps1 -Demo'
Write-Host "Your company:  copy $Profiles\example.yaml to <name>.yaml, edit it, and set 'profile: <name>' in settings.yaml"
Write-Host 'Every day:     powershell -ExecutionPolicy Bypass -File .\schedule.ps1   (after engines\claude\set-token.ps1)'
