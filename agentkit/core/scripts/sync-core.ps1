<#
.SYNOPSIS
  Pull AgentKit core, AGENTS.md, and adapters from the central repo.
.DESCRIPTION
  -Source may be a local path or a git URL (shallow-cloned to a temp dir).
  Syncs agentkit/core (including scripts/ and commands/), agentkit/INDEX.md,
  AGENTS.md, and all tool adapters (.agents/workflows and .claude/commands are
  synced from agentkit/core/commands).
  Current files are backed up to .agentkit-backup/<timestamp>/ first.
  agentkit/project/ is NEVER touched.
.EXAMPLE
  .\agentkit\core\scripts\sync-core.ps1 -Source https://github.com/acme/agentkit.git
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Source,
    [string]$Repo
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')

if (-not $Repo) {
    $RepoRoot = Get-AgentKitRepoRoot $PSScriptRoot
} else {
    $RepoRoot = (Resolve-Path -LiteralPath $Repo).Path
}

$tmp = $null
try {
    if ($Source -match '^(https?://|git@|ssh://|git://)' -or ($Source -match '\.git$' -and -not (Test-Path -LiteralPath $Source))) {
        if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw 'git is required for URL sources.' }
        $tmp = Join-Path ([IO.Path]::GetTempPath()) ("agentkit-sync-" + [guid]::NewGuid().ToString('N'))
        & git clone --depth 1 --quiet $Source $tmp
        if ($LASTEXITCODE -ne 0) { throw "git clone failed for $Source" }
        $SrcRoot = $tmp
    } else {
        $SrcRoot = (Resolve-Path -LiteralPath $Source).Path
    }
    if (-not (Test-Path -LiteralPath (Join-Path $SrcRoot 'agentkit/core'))) { throw "Source has no agentkit/core: $SrcRoot" }
    if ($SrcRoot.TrimEnd('\','/') -eq $RepoRoot.TrimEnd('\','/')) { throw 'Source and target are the same repository.' }

    $old = Get-AgentKitVersion $RepoRoot
    $new = Get-AgentKitVersion $SrcRoot

    $items = @('agentkit/core', 'agentkit/INDEX.md') + $script:AgentKitRootFiles + $script:AgentKitRootDirs
    $backupItems = $items + $script:AgentKitCommandDirs
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $backup = Join-Path $RepoRoot ".agentkit-backup/$stamp"
    foreach ($rel in $backupItems) {
        if (Test-Path -LiteralPath (Join-Path $RepoRoot $rel)) { [void](Copy-AgentKitItem $RepoRoot $backup $rel) }
    }

    $updated = @()
    foreach ($rel in $items) {
        if ($rel -like 'agentkit/project*') { continue }  # defensive: never touch project
        if (Copy-AgentKitItem $SrcRoot $RepoRoot $rel) { $updated += $rel }
    }

    $commandsSrc = Join-Path $SrcRoot 'agentkit/core/commands'
    foreach ($cmdDir in $script:AgentKitCommandDirs) {
        $src = if (Test-Path -LiteralPath $commandsSrc -PathType Container) { $commandsSrc } else { Join-Path $SrcRoot $cmdDir }
        if (Copy-AgentKitPath $src (Join-Path $RepoRoot $cmdDir)) { $updated += $cmdDir }
    }

    Write-Host "AgentKit core sync: VERSION $old -> $new" -ForegroundColor Cyan
    Write-Host "Backup: $backup"
    $updated | ForEach-Object { Write-Host "  ~ $_" -ForegroundColor Green }
    $projYaml = Join-Path $RepoRoot 'agentkit/project/project.yaml'
    if (Test-Path -LiteralPath $projYaml -PathType Leaf) {
        $pyContent = Get-Content -LiteralPath $projYaml -Raw -ErrorAction SilentlyContinue
        if ($pyContent -match '(?m)^agentkit_version\s*:\s*([^\r\n#]+)') {
            $declared = $Matches[1].Trim().Trim('"').Trim("'")
            if ($declared -ne $new) {
                Write-Host "Note: agentkit/project/project.yaml still declares agentkit_version: $declared (core is now $new). Update it when ready." -ForegroundColor Yellow
            }
        }
    }
    Write-Host 'agentkit/project/ untouched. Run agentkit/core/scripts/validate.ps1 next.'
}
finally {
    if ($tmp -and (Test-Path -LiteralPath $tmp)) { Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue }
}
