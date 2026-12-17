# Shared helpers for AgentKit PowerShell scripts (PS 5.1+ compatible).

# Adapter files (relative to repo root) that point agents at AGENTS.md.
$script:AgentKitRootFiles = @(
    'AGENTS.md',
    'CLAUDE.md',
    'GEMINI.md',
    '.windsurfrules',
    '.github/copilot-instructions.md',
    '.devin/knowledge.md'
)

# Adapter rule directories copied wholesale from the source repo root.
$script:AgentKitRootDirs = @(
    '.agents/rules',
    '.cursor/rules'
)

# Command adapter directories populated from agentkit/core/commands.
$script:AgentKitCommandDirs = @(
    '.agents/workflows',
    '.claude/commands'
)

# Starter directories created under agentkit/project/.
$script:AgentKitProjectDirs = @(
    'architecture',
    'product',
    'specifications',
    'guides',
    'personas',
    'adr',
    'security',
    'rules'
)

function Get-AgentKitRepoRoot([string]$ScriptDir) {
    return (Resolve-Path (Join-Path $ScriptDir '..\..\..')).Path
}

function Get-AgentKitVersion([string]$RepoRoot) {
    foreach ($rel in @('agentkit/core/VERSION', 'agentkit/VERSION', 'VERSION')) {
        $p = Join-Path $RepoRoot $rel
        if (Test-Path -LiteralPath $p -PathType Leaf) {
            return ((Get-Content -LiteralPath $p -TotalCount 1) -as [string]).Trim()
        }
    }
    return '(none)'
}

function Copy-AgentKitPath([string]$Src, [string]$Dst) {
    if (-not (Test-Path -LiteralPath $Src)) { return $false }
    $parent = Split-Path -Parent $Dst
    if ($parent -and -not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    if (Test-Path -LiteralPath $Src -PathType Container) {
        if (Test-Path -LiteralPath $Dst) { Remove-Item -LiteralPath $Dst -Recurse -Force }
        Copy-Item -LiteralPath $Src -Destination $Dst -Recurse -Force
    } else {
        Copy-Item -LiteralPath $Src -Destination $Dst -Force
    }
    return $true
}

function Copy-AgentKitItem([string]$SrcRoot, [string]$DstRoot, [string]$Rel) {
    return (Copy-AgentKitPath (Join-Path $SrcRoot $Rel) (Join-Path $DstRoot $Rel))
}
