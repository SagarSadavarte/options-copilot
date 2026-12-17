<#
.SYNOPSIS
    Exports a clean, standalone Core AgentKit GitHub Template repository (zero project-specific files).
.DESCRIPTION
    Creates a clean git-initialized directory containing ONLY:
      - AGENTS.md + all coding-agent adapters (.agents/, .claude/, .cursor/, .github/, .devin/, .windsurfrules, CLAUDE.md, GEMINI.md)
      - agentkit/INDEX.md
      - agentkit/core/ (100% project-agnostic)
      - agentkit/project/ (clean starter template — ZERO RecoveryIQ or project-specific content)
      - README.md + .gitignore
    Ready to push to GitHub and enable "Template repository".
.EXAMPLE
    .\agentkit\core\scripts\export-template.ps1 -Target I:\agentkit-template
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Target,

    [switch]$Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
& (Join-Path $ScriptDir 'install.ps1') -Target $Target -Force:$Force

# Write a clean template README.md and .gitignore
$Readme = @"
# AgentKit — Reusable Spec-Driven Framework for Coding Agents

> Click **Use this template** on GitHub (or run ``agentkit new <project-name>``) to start any new startup, POC, or product with uniform guardrails across Antigravity, Claude Code, Devin, Cursor, Copilot, and Windsurf.

## Quick Start

### Option 1: From GitHub Template
1. Click **Use this template → Create a new repository**.
2. Clone your new repo.
3. Fill in ``agentkit/project/BASELINE.md`` and ``agentkit/project/project.yaml``.
4. Open in Antigravity / Claude Code / Cursor / Devin and run ``/spec-new``.

### Option 2: From Local CLI (``agentkit``)
``````powershell
# One-time global CLI setup (Windows PowerShell)
.\agentkit\core\scripts\setup-cli.ps1
. `$PROFILE

# Create a new project anywhere
agentkit new my-new-poc D:\projects

# Sync core updates into an existing project
agentkit sync https://github.com/<your-username>/agentkit.git

# Validate specs, links, and secrets
agentkit validate
``````

See [AGENTS.md](AGENTS.md) and [agentkit/INDEX.md](agentkit/INDEX.md) for full documentation.
"@

$Gitignore = @"
.agentkit-backup/
.scratch-*/
.DS_Store
Thumbs.db
.env
*.local
"@

$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText((Join-Path $Target 'README.md'), $Readme, $Utf8NoBom)
[System.IO.File]::WriteAllText((Join-Path $Target '.gitignore'), $Gitignore, $Utf8NoBom)

# Validate the exported template
& (Join-Path $ScriptDir 'validate.ps1') -Repo $Target

Write-Host ""
Write-Host "Standalone AgentKit Template exported to: $Target"
Write-Host "Next steps to publish to GitHub:"
Write-Host "  cd `"$Target`""
Write-Host "  git init -b main"
Write-Host "  git add ."
Write-Host "  git commit -m `"feat: initial AgentKit v1.3.0 template`""
Write-Host "  git remote add origin https://github.com/<your-username>/agentkit.git"
Write-Host "  git push -u origin main"
Write-Host "  -> Then in GitHub: Settings -> General -> check 'Template repository'"
