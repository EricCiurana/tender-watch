<#
.SYNOPSIS
    Runs one Tender Watch review with Claude Code, non-interactively.
.DESCRIPTION
    Authentication: if engines\claude\set-token.ps1 saved a long-lived token, it
    is used (needed for the daily scheduled task); otherwise your normal Claude
    Code sign-in. No API key. Claude may only use the tenders MCP tools:
    everything else is denied.
.PARAMETER Demo
    Use the packaged demo snapshot (fictional company, real and fictional
    tenders) instead of today's official data. Saved as demo-<...>.
    Each demo run starts from scratch.
.PARAMETER Profile
    Run for this profile (profiles\<name>.yaml) instead of the one settings.yaml
    names. The daily task uses it for each profile in daily_profiles.
#>
[CmdletBinding()]
param(
    [switch]$Demo,
    [string]$Profile = ''
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\common.ps1')

$Workspace = Get-Workspace $Demo
$McpConfig = Join-Path $Workspace 'mcp.json'
$TokenFile = Join-Path $AgentHome 'secrets\claude-oauth-token.dpapi'
if (-not (Test-Path $McpConfig)) { throw 'Tender Watch is not installed (or is outdated). Run install.ps1.' }
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) { throw 'Claude Code (claude) is not installed or not on PATH.' }

if ($Profile) {
    if ($Demo) { throw 'The demo has its own profile: use -Demo or -Profile, not both.' }
    if ($Profile -notmatch '^[A-Za-z0-9_.-]+$') { throw "Not a profile name: $Profile" }
    # The same MCP server, told which profile to use.
    $config = [IO.File]::ReadAllText($McpConfig) | ConvertFrom-Json
    $server = $config.mcpServers.tenders
    $vars = [ordered]@{}
    if ($server.env) { foreach ($v in $server.env.PSObject.Properties) { $vars[$v.Name] = $v.Value } }
    $vars['TW_PROFILE'] = $Profile
    $server | Add-Member -NotePropertyName env -NotePropertyValue ([pscustomobject]$vars) -Force
    $McpConfig = Join-Path $Workspace "mcp-$Profile.json"
    [IO.File]::WriteAllText($McpConfig, ($config | ConvertTo-Json -Depth 6), (New-Object Text.UTF8Encoding $false))
}

$allowed = ($AllTools | ForEach-Object { "mcp__tenders__$_" }) -join ','
$denied  = 'Bash,Edit,Write,WebFetch,WebSearch'
$prompt  = "Run today's tender review. Follow AGENTS.md."

if ($Demo) { Reset-Demo }

Push-Location $Workspace
try {
    if (Test-Path $TokenFile) {
        # Decrypted only for this process and its child; never written anywhere.
        $secure = (Get-Content $TokenFile -Raw).Trim() | ConvertTo-SecureString
        $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
        try { $env:CLAUDE_CODE_OAUTH_TOKEN = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
        finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
    }
    & claude -p $prompt --mcp-config $McpConfig --strict-mcp-config --allowedTools $allowed --disallowedTools $denied
    exit $LASTEXITCODE
}
finally {
    Remove-Item Env:CLAUDE_CODE_OAUTH_TOKEN -ErrorAction SilentlyContinue
    Pop-Location
}
