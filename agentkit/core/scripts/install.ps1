<#
.SYNOPSIS
  Install AgentKit into a target repository.
.DESCRIPTION
  Copies agentkit/core (including scripts/ and commands/), agentkit/INDEX.md,
  AGENTS.md, and all agent adapter files/directories into the target.
  Populates .agents/workflows and .claude/commands from agentkit/core/commands.
  Scaffolds agentkit/project/ only where files are absent. Existing project/
  files are NEVER overwritten. Core/adapter items that already exist in the
  target are skipped unless -Force is given.
.EXAMPLE
  .\agentkit\core\scripts\install.ps1 -Target C:\src\my-service
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Target,
    [switch]$Force
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')

$SourceRoot = Get-AgentKitRepoRoot $PSScriptRoot
if (-not (Test-Path -LiteralPath $Target)) { New-Item -ItemType Directory -Path $Target -Force | Out-Null }
$TargetRoot = (Resolve-Path -LiteralPath $Target).Path
if ($TargetRoot.TrimEnd('\','/') -eq $SourceRoot.TrimEnd('\','/')) { throw 'Target must differ from the source repository.' }

$copied = @(); $skipped = @(); $created = @(); $kept = @()

$items = @('agentkit/core', 'agentkit/INDEX.md') + $script:AgentKitRootFiles + $script:AgentKitRootDirs
foreach ($rel in $items) {
    if (-not (Test-Path -LiteralPath (Join-Path $SourceRoot $rel))) { continue }
    if ((Test-Path -LiteralPath (Join-Path $TargetRoot $rel)) -and -not $Force) { $skipped += $rel; continue }
    if (Copy-AgentKitItem $SourceRoot $TargetRoot $rel) { $copied += $rel }
}

# Populate slash-command adapters from agentkit/core/commands
$commandsSrc = Join-Path $SourceRoot 'agentkit/core/commands'
foreach ($cmdDir in $script:AgentKitCommandDirs) {
    $src = if (Test-Path -LiteralPath $commandsSrc -PathType Container) { $commandsSrc } else { Join-Path $SourceRoot $cmdDir }
    if (-not (Test-Path -LiteralPath $src)) { continue }
    $dst = Join-Path $TargetRoot $cmdDir
    if ((Test-Path -LiteralPath $dst) -and -not $Force) { $skipped += $cmdDir; continue }
    if (Copy-AgentKitPath $src $dst) { $copied += $cmdDir }
}

# Scaffold project skeleton (never overwrite).
$tpl = Join-Path $PSScriptRoot 'templates/project'
$proj = Join-Path $TargetRoot 'agentkit/project'
foreach ($d in $script:AgentKitProjectDirs) {
    $p = Join-Path $proj $d
    if (-not (Test-Path -LiteralPath $p)) {
        New-Item -ItemType Directory -Path $p -Force | Out-Null
        if ($d -ne 'specifications') { Set-Content -LiteralPath (Join-Path $p '.gitkeep') -Value '' }
        $created += "agentkit/project/$d/"
    }
}
$files = @{
    'BASELINE.md'               = (Join-Path $tpl 'BASELINE.md')
    'project.yaml'              = (Join-Path $tpl 'project.yaml')
    'specifications/README.md'  = (Join-Path $tpl 'specs-README.md')
}
foreach ($k in $files.Keys) {
    $dst = Join-Path $proj $k
    if (Test-Path -LiteralPath $dst) { $kept += "agentkit/project/$k"; continue }
    Copy-Item -LiteralPath $files[$k] -Destination $dst
    $created += "agentkit/project/$k"
}

Write-Host "AgentKit install -> $TargetRoot (version $(Get-AgentKitVersion $SourceRoot))" -ForegroundColor Cyan
Write-Host "Copied   ($($copied.Count)):";  $copied  | ForEach-Object { Write-Host "  + $_" -ForegroundColor Green }
Write-Host "Skipped  ($($skipped.Count)) [exists; use -Force]:"; $skipped | ForEach-Object { Write-Host "  = $_" -ForegroundColor Yellow }
Write-Host "Scaffold ($($created.Count)):"; $created | ForEach-Object { Write-Host "  + $_" -ForegroundColor Green }
Write-Host "Kept project files ($($kept.Count)):"; $kept | ForEach-Object { Write-Host "  = $_" }
Write-Host 'Next: fill in agentkit/project/BASELINE.md and project.yaml, then run agentkit/core/scripts/validate.ps1.'
