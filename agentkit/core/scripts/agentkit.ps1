<#
.SYNOPSIS
    AgentKit unified CLI wrapper.
.DESCRIPTION
    Provides a single CLI entrypoint for AgentKit operations:
      agentkit new <name> [targetDir] [-Profile <p>] [-Stage <s>] [-Stack <st>] [-UiShell] [-NoGit] [-Force]
      agentkit install <targetDir> [-Force]
      agentkit sync <sourceRepoOrGitUrl> [targetRepo]
      agentkit validate [targetRepo]
      agentkit version
      agentkit help
.EXAMPLE
    agentkit new my-poc D:\projects -Profile backend-api -Stage mvp -Stack python
    agentkit install D:\projects\existing-repo
    agentkit sync https://github.com/<you>/agentkit.git
    agentkit validate
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$Command = 'help',

    [Parameter(Position = 1)]
    [string]$Arg1,

    [Parameter(Position = 2)]
    [string]$Arg2,

    [ValidateSet('fullstack', 'backend-api', 'frontend', 'ai-service', 'cli', 'library')]
    [string]$Profile = 'fullstack',

    [ValidateSet('mvp', 'production')]
    [string]$Stage = 'mvp',

    [ValidateSet('custom', 'java-spring', 'ts-node', 'angular', 'python', 'java-angular')]
    [string]$Stack = 'custom',

    [switch]$UiShell,

    [switch]$NoGit,

    [switch]$Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$CoreDir   = Split-Path -Parent $ScriptDir

function Show-Usage {
    $ver = if (Test-Path (Join-Path $CoreDir 'VERSION')) { (Get-Content (Join-Path $CoreDir 'VERSION') -Raw).Trim() } else { 'unknown' }
    Write-Host @"
AgentKit CLI v$ver

Usage:
  agentkit new <name> [targetDir] [-Profile <p>] [-Stage <s>] [-Stack <st>] [-UiShell] [-NoGit] [-Force]
                                              Create a new AgentKit-governed project
  agentkit install <targetDir> [-Force]       Install AgentKit into an existing repository
  agentkit sync <source> [targetRepo]         Sync AgentKit core/ + adapters from a local path or git URL
  agentkit validate [targetRepo]              Validate config, specs, SDD gates, links, and secrets
  agentkit version                            Print AgentKit Core version
  agentkit help                               Show this help message

Profiles: fullstack (default), backend-api, frontend, ai-service, cli, library
Stages:   mvp (default), production
Stacks:   custom (default), java-spring, java-angular, ts-node, angular, python

Examples:
  agentkit new options-copilot D:\projects
  agentkit new billing-api D:\projects -Profile backend-api -Stage mvp -Stack java-spring
  agentkit new my-cli -Profile cli -Stack python
  agentkit install D:\projects\existing-app
  agentkit sync https://github.com/<you>/agentkit.git
  agentkit validate
"@
}

switch ($Command.ToLowerInvariant()) {
    'new' {
        if ([string]::IsNullOrWhiteSpace($Arg1)) {
            Write-Error "Missing project name. Usage: agentkit new <name> [targetDir] [-Profile <p>] [-Stage <s>] [-Stack <st>] [-NoGit] [-Force]"
            exit 1
        }
        $targetDir = if ([string]::IsNullOrWhiteSpace($Arg2)) { (Get-Location).Path } else { $Arg2 }
        $params = @{
            Name    = $Arg1
            Target  = $targetDir
            Profile = $Profile
            Stage   = $Stage
            Stack   = $Stack
        }
        if ($UiShell) { $params['UiShell'] = $true }
        if ($NoGit) { $params['NoGit'] = $true }
        if ($Force) { $params['Force'] = $true }
        & (Join-Path $ScriptDir 'new-project.ps1') @params
        if (Test-Path variable:LASTEXITCODE) { exit $LASTEXITCODE } else { exit 0 }
    }
    'install' {
        if ([string]::IsNullOrWhiteSpace($Arg1)) {
            Write-Error "Missing target directory. Usage: agentkit install <targetDir> [-Force]"
            exit 1
        }
        $params = @{ Target = $Arg1 }
        if ($Force) { $params['Force'] = $true }
        & (Join-Path $ScriptDir 'install.ps1') @params
        if (Test-Path variable:LASTEXITCODE) { exit $LASTEXITCODE } else { exit 0 }
    }
    'sync' {
        if ([string]::IsNullOrWhiteSpace($Arg1)) {
            Write-Error "Missing source path or git URL. Usage: agentkit sync <source> [targetRepo]"
            exit 1
        }
        $targetRepo = if ([string]::IsNullOrWhiteSpace($Arg2)) { (Get-Location).Path } else { $Arg2 }
        & (Join-Path $ScriptDir 'sync-core.ps1') -Source $Arg1 -Repo $targetRepo
        if (Test-Path variable:LASTEXITCODE) { exit $LASTEXITCODE } else { exit 0 }
    }
    'validate' {
        $targetRepo = if ([string]::IsNullOrWhiteSpace($Arg1)) { (Get-Location).Path } else { $Arg1 }
        & (Join-Path $ScriptDir 'validate.ps1') -Repo $targetRepo
        if (Test-Path variable:LASTEXITCODE) { exit $LASTEXITCODE } else { exit 0 }
    }
    'version' {
        $verFile = Join-Path $CoreDir 'VERSION'
        if (Test-Path $verFile) {
            Write-Host "AgentKit Core $((Get-Content $verFile -Raw).Trim())"
        } else {
            Write-Host "AgentKit Core (VERSION file not found)"
        }
        exit 0
    }
    { $_ -in @('help', '-h', '--help', '') } {
        Show-Usage
        exit 0
    }
    default {
        Write-Error "Unknown command '$Command'. Run 'agentkit help' for usage."
        exit 1
    }
}
