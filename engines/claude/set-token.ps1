<#
.SYNOPSIS
    Saves a long-lived Claude Code token for the daily scheduled task.
.DESCRIPTION
    The normal Claude Code sign-in expires within a day or so, which breaks
    unattended runs. "claude setup-token" creates a token valid for one year
    (Pro, Max, Team or Enterprise plans). This script stores it encrypted with
    Windows DPAPI: only your Windows user, on this computer, can decrypt it.
    It is never printed, logged or committed.
.PARAMETER FromWinUpdateGuardian
    Copy the token already saved for WinUpdate Guardian (same Windows user),
    instead of pasting one. The encrypted file is copied as it is.
.PARAMETER Remove
    Delete the saved token.
#>
[CmdletBinding()]
param(
    [switch]$FromWinUpdateGuardian,
    [switch]$Remove
)
$ErrorActionPreference = 'Stop'

$TokenFile = Join-Path $env:LOCALAPPDATA 'tender-watch\secrets\claude-oauth-token.dpapi'

if ($Remove) {
    Remove-Item $TokenFile -ErrorAction SilentlyContinue
    Write-Host 'Token removed. Runs will use your normal Claude Code sign-in.'
    return
}

New-Item -ItemType Directory -Force -Path (Split-Path $TokenFile) | Out-Null

if ($FromWinUpdateGuardian) {
    $source = Join-Path $env:LOCALAPPDATA 'winupdate-guardian\secrets\claude-oauth-token.dpapi'
    if (-not (Test-Path $source)) { throw "No token saved for WinUpdate Guardian ($source)." }
    # Check that this Windows user can decrypt it, without showing it.
    $null = (Get-Content $source -Raw).Trim() | ConvertTo-SecureString
    Copy-Item $source $TokenFile -Force
    Write-Host "Copied, still encrypted for your Windows user only: $TokenFile"
    return
}

Write-Host '1. In ANOTHER PowerShell window, run:  claude setup-token'
Write-Host '   Sign in in the browser, then copy the token it prints (it starts with sk-ant-oat01-).'
Write-Host '2. Paste it here. Nothing will be shown while you paste.'
$secure = Read-Host 'Token' -AsSecureString

$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
    $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
    if ([string]::IsNullOrWhiteSpace($plain)) { throw 'No token was pasted.' }
    if ($plain -notmatch '^sk-ant-oat01-') {
        Write-Warning 'This does not look like a token from "claude setup-token". Saving it anyway.'
    }
}
finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    $plain = $null
}

$secure | ConvertFrom-SecureString | Set-Content -Path $TokenFile -Encoding ASCII
Write-Host "Saved, encrypted for your Windows user only: $TokenFile"
Write-Host 'Claude Code runs of Tender Watch will use it from now on.'
