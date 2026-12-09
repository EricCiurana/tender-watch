<#
.SYNOPSIS
    Runs one Tender Watch review with Antigravity CLI (agy), non-interactively.
.DESCRIPTION
    Uses your Antigravity sign-in. The workspace's .agents\mcp_config.json enables
    only the tenders tools, and install.ps1 allows them with mcp(tenders/*).
    No --mode: agy uses auto mode where the account has it, otherwise its default
    mode. Terminal sandbox on. Isolation is weaker than with Claude Code.
.PARAMETER Demo
    Use the packaged demo snapshot instead of today's official data.
    Each demo run starts from scratch.
#>
[CmdletBinding()]
param(
    [switch]$Demo
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\common.ps1')

$Workspace = Get-Workspace $Demo
if (-not (Test-Path (Join-Path $Workspace '.agents\mcp_config.json'))) { throw 'Tender Watch is not installed (or is outdated). Run install.ps1.' }
if (-not (Get-Command agy -ErrorAction SilentlyContinue)) { throw 'Antigravity CLI (agy) is not installed or not on PATH.' }

$prompt = "Run today's tender review. Follow AGENTS.md."

if ($Demo) { Reset-Demo }

Push-Location $Workspace
try {
    & agy -p $prompt --sandbox --print-timeout 20m
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
