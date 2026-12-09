<#
.SYNOPSIS
    Runs one Tender Watch review with Claude Code, non-interactively.
.DESCRIPTION
    Uses your Claude Code sign-in (no API key). Claude may only use the
    tenders MCP tools: everything else is denied.
.PARAMETER Demo
    Use the packaged demo snapshot (fictional company, real and fictional
    tenders) instead of today's official data. Saved as demo-<...>.
    Each demo run starts from scratch.
#>
[CmdletBinding()]
param(
    [switch]$Demo
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\common.ps1')

$Workspace = Get-Workspace $Demo
$McpConfig = Join-Path $Workspace 'mcp.json'
if (-not (Test-Path $McpConfig)) { throw 'Tender Watch is not installed (or is outdated). Run install.ps1.' }
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) { throw 'Claude Code (claude) is not installed or not on PATH.' }

$allowed = ($AllTools | ForEach-Object { "mcp__tenders__$_" }) -join ','
$denied  = 'Bash,Edit,Write,WebFetch,WebSearch'
$prompt  = "Run today's tender review. Follow AGENTS.md."

if ($Demo) { Reset-Demo }

Push-Location $Workspace
try {
    & claude -p $prompt --mcp-config $McpConfig --strict-mcp-config --allowedTools $allowed --disallowedTools $denied
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
