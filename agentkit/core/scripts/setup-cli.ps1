<#
.SYNOPSIS
    Installs the global `agentkit` PowerShell command into the user's PowerShell profile.
.DESCRIPTION
    Adds a lightweight `function agentkit` block to $PROFILE pointing to agentkit.ps1
    so you can run `agentkit new my-poc`, `agentkit validate`, etc. from any terminal.
#>
[CmdletBinding()]
param(
    [string]$AgentKitScript = ''
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if ([string]::IsNullOrWhiteSpace($AgentKitScript)) {
    $AgentKitScript = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'agentkit.ps1'
}

$ResolvedScript = (Resolve-Path $AgentKitScript).Path
$ProfilePath = $PROFILE
$ProfileDir = Split-Path -Parent $ProfilePath

if (-not (Test-Path $ProfileDir)) {
    New-Item -ItemType Directory -Force -Path $ProfileDir | Out-Null
}
if (-not (Test-Path $ProfilePath)) {
    New-Item -ItemType File -Force -Path $ProfilePath | Out-Null
}

$MarkerStart = '# >>> AgentKit CLI >>>'
$MarkerEnd   = '# <<< AgentKit CLI <<<'
$Block = @"
$MarkerStart
function agentkit {
    & '$ResolvedScript' @args
}
$MarkerEnd
"@

$Content = Get-Content -Path $ProfilePath -Raw -ErrorAction SilentlyContinue
if ($null -eq $Content) { $Content = '' }

$Pattern = [regex]::Escape($MarkerStart) + '[\s\S]*?' + [regex]::Escape($MarkerEnd)
if ($Content -match $Pattern) {
    $Updated = [regex]::Replace($Content, $Pattern, $Block)
} else {
    $Sep = if ($Content.Length -gt 0 -and -not $Content.EndsWith("`n")) { "`r`n`r`n" } else { "`r`n" }
    $Updated = $Content + $Sep + $Block + "`r`n"
}

[System.IO.File]::WriteAllText($ProfilePath, $Updated, (New-Object System.Text.UTF8Encoding($false)))
Write-Host "Installed global 'agentkit' command into: $ProfilePath"
Write-Host "Points to: $ResolvedScript"
Write-Host "Reload your profile with:  . `$PROFILE"
Write-Host "Then try:                  agentkit help"
