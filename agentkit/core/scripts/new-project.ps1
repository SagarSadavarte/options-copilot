<#
.SYNOPSIS
  Scaffold a brand-new AgentKit-enabled project repository.
.DESCRIPTION
  Creates <Target>\<Name>\ as the new project repo root containing:
    - agentkit/ (core/ including scripts/ and commands/, INDEX.md, and starter project/)
    - Profile-appropriate top-level engineering directories (fullstack, backend-api,
      frontend, ai-service, cli, library)
    - AGENTS.md and all tool adapters (.agents/, .claude/, .cursor/, .github/, .devin/,
      .windsurfrules, CLAUDE.md, GEMINI.md)
    - Day-1 essentials: .github/workflows/agentkit-validate.yml, .env.example,
      README.md, .gitignore, and optional git initialization
.EXAMPLE
  .\agentkit\core\scripts\new-project.ps1 -Name options-copilot -Target D:\projects
.EXAMPLE
  .\agentkit\core\scripts\new-project.ps1 -Name billing-api -Target D:\projects -Profile backend-api -Stage mvp -Stack java-spring
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Name,
    [Parameter(Mandatory = $true)][string]$Target,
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
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')

if ([string]::IsNullOrWhiteSpace($Name) -or $Name -match '[/\\:*?"<>|]') {
    throw "Invalid project name '$Name'. Use a simple folder name (e.g. 'options-copilot' or 'billing-api')."
}

$SourceRoot = Get-AgentKitRepoRoot $PSScriptRoot
if (-not (Test-Path -LiteralPath $Target)) {
    New-Item -ItemType Directory -Path $Target -Force | Out-Null
}
$ParentRoot = (Resolve-Path -LiteralPath $Target).Path
$ProjectRoot = Join-Path $ParentRoot $Name

if ($ProjectRoot.TrimEnd('\','/') -eq $SourceRoot.TrimEnd('\','/')) {
    throw 'New project path must differ from the source AgentKit repository.'
}

if ((Test-Path -LiteralPath $ProjectRoot) -and -not $Force) {
    $existing = Get-ChildItem -LiteralPath $ProjectRoot -Force -ErrorAction SilentlyContinue
    if ($existing -and $existing.Count -gt 0) {
        throw "Target project directory already exists and is not empty: $ProjectRoot (use -Force to overwrite)."
    }
}

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
function Write-Utf8File([string]$Path, [string]$Content) {
    $dir = Split-Path -Parent $Path
    if ($dir -and -not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
    [System.IO.File]::WriteAllText($Path, $Content, $utf8NoBom)
}

$akVersion = Get-AgentKitVersion $SourceRoot
New-Item -ItemType Directory -Path $ProjectRoot -Force | Out-Null

# 1. Copy AgentKit core, INDEX.md, AGENTS.md, and rule adapters
$items = @('agentkit/core', 'agentkit/INDEX.md') + $script:AgentKitRootFiles + $script:AgentKitRootDirs
foreach ($rel in $items) {
    [void](Copy-AgentKitItem $SourceRoot $ProjectRoot $rel)
}

# 2. Populate slash-command adapters from agentkit/core/commands
$commandsSrc = Join-Path $SourceRoot 'agentkit/core/commands'
foreach ($cmdDir in $script:AgentKitCommandDirs) {
    $src = if (Test-Path -LiteralPath $commandsSrc -PathType Container) { $commandsSrc } else { Join-Path $SourceRoot $cmdDir }
    [void](Copy-AgentKitPath $src (Join-Path $ProjectRoot $cmdDir))
}

# 3. Determine profile layout, directories, and default conditional rule exclusions
$topDirs = [ordered]@{}
$layoutLines = @()
$notApplicableRules = @()

switch ($Profile) {
    'fullstack' {
        $topDirs['backend']   = "# Backend`n`nBackend services and domain modules for $Name.`n"
        $topDirs['frontend']  = "# Frontend`n`nWeb/client applications and UI modules for $Name.`n"
        $topDirs['infra']     = "# Infrastructure`n`nInfrastructure-as-code, deployment manifests, and local environment configs for $Name.`n"
        $topDirs['contracts'] = "# Contracts`n`nShared API specifications, event schemas, and interface contracts for $Name.`n"
        $layoutLines = @(
            '  backend: backend/'
            '  frontend: frontend/'
            '  infra: infra/'
            '  contracts: contracts/'
        )
    }
    'backend-api' {
        $topDirs['backend']   = "# Backend`n`nBackend services and domain modules for $Name.`n"
        $topDirs['infra']     = "# Infrastructure`n`nInfrastructure-as-code, deployment manifests, and local environment configs for $Name.`n"
        $topDirs['contracts'] = "# Contracts`n`nShared API specifications, event schemas, and interface contracts for $Name.`n"
        $layoutLines = @(
            '  backend: backend/'
            '  frontend: not_applicable   # Headless backend API repository'
            '  infra: infra/'
            '  contracts: contracts/'
        )
    }
    'frontend' {
        $topDirs['frontend']  = "# Frontend`n`nWeb/client applications and UI modules for $Name.`n"
        $topDirs['infra']     = "# Infrastructure`n`nDeployment manifests and hosting configuration for $Name.`n"
        $layoutLines = @(
            '  backend: not_applicable    # Frontend-only repository'
            '  frontend: frontend/'
            '  infra: infra/'
            '  contracts: not_applicable  # Consumes external API contracts'
        )
        $notApplicableRules = @(
            @{ id = 'CR-OUTBOX-001'; reason = 'Frontend-only repository with no database/broker transactional outbox' }
        )
    }
    'ai-service' {
        $topDirs['backend']   = "# Backend`n`nAPI and orchestration services for $Name.`n"
        $topDirs['ai']        = "# AI`n`nPrompts, retrieval pipelines, evaluation datasets, and model adapters for $Name.`n"
        $topDirs['infra']     = "# Infrastructure`n`nInfrastructure-as-code, deployment manifests, and local environment configs for $Name.`n"
        $topDirs['contracts'] = "# Contracts`n`nShared API specifications and interface contracts for $Name.`n"
        $layoutLines = @(
            '  backend: backend/'
            '  ai: ai/'
            '  frontend: not_applicable   # Headless AI service repository'
            '  infra: infra/'
            '  contracts: contracts/'
        )
    }
    'cli' {
        $topDirs['src']   = "# Source`n`nCLI source code for $Name.`n"
        $topDirs['tests'] = "# Tests`n`nAutomated unit and integration tests for $Name.`n"
        $layoutLines = @(
            '  src: src/'
            '  tests: tests/'
            '  backend: not_applicable    # Standalone CLI repository'
            '  frontend: not_applicable   # Standalone CLI repository'
            '  infra: not_applicable      # Packaged CLI; no server infrastructure'
            '  contracts: not_applicable  # No external API/event contracts'
        )
        $notApplicableRules = @(
            @{ id = 'CR-OUTBOX-001'; reason = 'Standalone CLI repository; no database/broker transactional outbox' }
            @{ id = 'CR-API-001';    reason = 'Standalone CLI repository; no HTTP/RPC API surface' }
        )
    }
    'library' {
        $topDirs['src']   = "# Source`n`nLibrary source code for $Name.`n"
        $topDirs['tests'] = "# Tests`n`nAutomated unit and integration tests for $Name.`n"
        $layoutLines = @(
            '  src: src/'
            '  tests: tests/'
            '  backend: not_applicable    # Reusable library package'
            '  frontend: not_applicable   # Reusable library package'
            '  infra: not_applicable      # Packaged library; no server infrastructure'
            '  contracts: not_applicable  # Public API is defined by package exports'
        )
        $notApplicableRules = @(
            @{ id = 'CR-OUTBOX-001'; reason = 'Reusable library package; no database/broker transactional outbox' }
            @{ id = 'CR-API-001';    reason = 'Reusable library package; no HTTP/RPC API surface' }
        )
    }
}

# 4. Determine stack defaults for project.yaml
$stackCfg = @{
    language          = '<e.g. Java 21 / TypeScript / Python 3.12>'
    backend_framework = '<e.g. Spring Boot 3.x / FastAPI / Express / none>'
    frontend          = '<e.g. Angular / React / none>'
    database          = '<e.g. PostgreSQL / none>'
    messaging         = '<e.g. Apache Kafka / none>'
    build             = '<e.g. Maven / Gradle / npm / uv>'
    standards         = @(
        'core/standards/standard-testing.md'
        'core/standards/standard-security.md'
        'core/standards/standard-documentation.md'
    )
    personas          = @(
        'core/personas/persona-product-owner.md'
        'core/personas/persona-ddd-architect.md'
        'core/personas/persona-security-engineer.md'
    )
}

switch ($Stack) {
    'java-spring' {
        $stackCfg.language          = 'Java 21'
        $stackCfg.backend_framework = 'Spring Boot 3.x'
        $stackCfg.frontend          = 'none'
        $stackCfg.database          = 'PostgreSQL'
        $stackCfg.messaging         = 'Apache Kafka'
        $stackCfg.build             = 'Maven'
        $stackCfg.standards         = @(
            'core/standards/standard-java.md'
            'core/standards/standard-spring-boot.md'
            'core/standards/standard-rest-api.md'
            'core/standards/standard-postgresql.md'
            'core/standards/standard-testing.md'
            'core/standards/standard-security.md'
            'core/standards/standard-api-security.md'
            'core/standards/standard-documentation.md'
        )
        $stackCfg.personas          = @(
            'core/personas/persona-product-owner.md'
            'core/personas/persona-ddd-architect.md'
            'core/personas/persona-backend-engineer.md'
            'core/personas/persona-security-engineer.md'
            'core/personas/persona-qa-engineer.md'
        )
    }
    'java-angular' {
        $stackCfg.language          = 'Java 21 / TypeScript'
        $stackCfg.backend_framework = 'Spring Boot 3.x'
        $stackCfg.frontend          = 'Angular'
        $stackCfg.database          = 'PostgreSQL'
        $stackCfg.messaging         = 'Apache Kafka'
        $stackCfg.build             = 'Maven / npm'
        $stackCfg.standards         = @(
            'core/standards/standard-java.md'
            'core/standards/standard-spring-boot.md'
            'core/standards/standard-angular.md'
            'core/standards/standard-rest-api.md'
            'core/standards/standard-postgresql.md'
            'core/standards/standard-testing.md'
            'core/standards/standard-security.md'
            'core/standards/standard-api-security.md'
            'core/standards/standard-documentation.md'
        )
        $stackCfg.personas          = @(
            'core/personas/persona-product-owner.md'
            'core/personas/persona-ddd-architect.md'
            'core/personas/persona-backend-engineer.md'
            'core/personas/persona-frontend-engineer.md'
            'core/personas/persona-security-engineer.md'
            'core/personas/persona-qa-engineer.md'
        )
    }
    'ts-node' {
        $stackCfg.language          = 'TypeScript'
        $stackCfg.backend_framework = 'Node.js'
        $stackCfg.frontend          = 'none'
        $stackCfg.database          = 'PostgreSQL'
        $stackCfg.messaging         = 'none'
        $stackCfg.build             = 'npm'
        $stackCfg.standards         = @(
            'core/standards/standard-rest-api.md'
            'core/standards/standard-testing.md'
            'core/standards/standard-security.md'
            'core/standards/standard-api-security.md'
            'core/standards/standard-documentation.md'
        )
        $stackCfg.personas          = @(
            'core/personas/persona-product-owner.md'
            'core/personas/persona-backend-engineer.md'
            'core/personas/persona-security-engineer.md'
            'core/personas/persona-qa-engineer.md'
        )
    }
    'angular' {
        $stackCfg.language          = 'TypeScript'
        $stackCfg.backend_framework = 'none'
        $stackCfg.frontend          = 'Angular'
        $stackCfg.database          = 'none'
        $stackCfg.messaging         = 'none'
        $stackCfg.build             = 'npm'
        $stackCfg.standards         = @(
            'core/standards/standard-angular.md'
            'core/standards/standard-testing.md'
            'core/standards/standard-security.md'
            'core/standards/standard-documentation.md'
        )
        $stackCfg.personas          = @(
            'core/personas/persona-product-owner.md'
            'core/personas/persona-frontend-engineer.md'
            'core/personas/persona-security-engineer.md'
            'core/personas/persona-qa-engineer.md'
        )
    }
    'python' {
        $stackCfg.language          = 'Python 3.12'
        $stackCfg.backend_framework = 'FastAPI'
        $stackCfg.frontend          = 'none'
        $stackCfg.database          = 'PostgreSQL'
        $stackCfg.messaging         = 'none'
        $stackCfg.build             = 'uv'
        $stackCfg.standards         = @(
            'core/standards/standard-rest-api.md'
            'core/standards/standard-testing.md'
            'core/standards/standard-security.md'
            'core/standards/standard-api-security.md'
            'core/standards/standard-documentation.md'
        )
        $stackCfg.personas          = @(
            'core/personas/persona-product-owner.md'
            'core/personas/persona-backend-engineer.md'
            'core/personas/persona-security-engineer.md'
            'core/personas/persona-qa-engineer.md'
        )
    }
}

if ($Profile -eq 'ai-service') {
    if ($stackCfg.standards -notcontains 'core/standards/standard-ai-security.md') {
        $stackCfg.standards += 'core/standards/standard-ai-security.md'
    }
    if ($stackCfg.personas -notcontains 'core/personas/persona-ai-engineer.md') {
        $stackCfg.personas += 'core/personas/persona-ai-engineer.md'
    }
}

# 5. Scaffold agentkit/project/
$tpl = Join-Path $PSScriptRoot 'templates/project'
$proj = Join-Path $ProjectRoot 'agentkit/project'
foreach ($d in $script:AgentKitProjectDirs) {
    $p = Join-Path $proj $d
    New-Item -ItemType Directory -Path $p -Force | Out-Null
    if ($d -ne 'specifications') {
        Write-Utf8File (Join-Path $p '.gitkeep') ''
    }
}

$baseline = ([System.IO.File]::ReadAllText((Join-Path $tpl 'BASELINE.md'), $utf8NoBom)) -replace '<Project Name>', $Name
Write-Utf8File (Join-Path $proj 'BASELINE.md') $baseline
Copy-Item -LiteralPath (Join-Path $tpl 'specs-README.md') -Destination (Join-Path $proj 'specifications/README.md') -Force

$standardsYaml = ($stackCfg.standards | ForEach-Object { "    - $_" }) -join "`n"
$personasYaml  = ($stackCfg.personas  | ForEach-Object { "    - $_" }) -join "`n"
$layoutYaml    = $layoutLines -join "`n"
if ($notApplicableRules.Count -eq 0) {
    $naYaml = "  not_applicable: []"
} else {
    $naItems = $notApplicableRules | ForEach-Object {
        "    - id: $($_.id)`n      reason: `"$($_.reason)`""
    }
    $naYaml = "  not_applicable:`n" + ($naItems -join "`n")
}

$projectYaml = @"
# AgentKit project configuration
# Authoritative state: agentkit/project/BASELINE.md
name: $Name
description: <short project description>
version: 0.1.0
agentkit_version: $akVersion

# Archetype & delivery stage
profile: $Profile          # fullstack | backend-api | frontend | ai-service | cli | library
stage: $Stage                  # mvp | production (see core/workflows/sdd-lifecycle.md)

# Top-level repository layout.
# Mark unused areas as "not_applicable" with a short comment explaining why.
layout:
$layoutYaml

stack:
  language: $($stackCfg.language)
  backend_framework: $($stackCfg.backend_framework)
  frontend: $($stackCfg.frontend)
  database: $($stackCfg.database)
  messaging: $($stackCfg.messaging)
  build: $($stackCfg.build)

commands:
  # TODO: Replace with exact commands for this repository.
  build: "<build command>"
  test: "<unit test command>"
  integration_test: "<integration test command>"
  lint: "<lint command>"
  format: "<format command>"
  format_check: "<format check command>"
  run: "<local run command>"

standards:
  enabled:
$standardsYaml

personas:
  base: core/personas/persona-base.md
  active:
$personasYaml

rules:
  core: core/rules/
  project: project/rules/
  # Declare conditional core rules that do not apply to this repository (reason is required).
  # Non-negotiable universal rules (CR-SEC-001, CR-SEC-002, CR-SDD-001, CR-SCOPE-001,
  # CR-VERIFY-001, CR-TDD-001, CR-TDD-002, CR-GIT-001, CR-DEP-001) may NEVER be disabled.
$naYaml

locked_paths:
  - agentkit/project/architecture/**
  - agentkit/project/BASELINE.md

modules:
  # TODO: Register modules as they are planned.
  # - { id: M01, name: Example Module, path: specifications/M01-example, status: "Not Started" }
"@
Write-Utf8File (Join-Path $proj 'project.yaml') $projectYaml

if ($UiShell) {
    $uiShellTpl = Join-Path $tpl 'ui-shell.json'
    if (Test-Path -LiteralPath $uiShellTpl) {
        $uiShellJson = ([System.IO.File]::ReadAllText($uiShellTpl, $utf8NoBom)) -replace '\{\{PROJECT_NAME\}\}', $Name
        Write-Utf8File (Join-Path $proj 'config/ui-shell.json') $uiShellJson
    }
}

# 6. Create profile-appropriate top-level engineering directories
foreach ($d in $topDirs.Keys) {
    $dirPath = Join-Path $ProjectRoot $d
    New-Item -ItemType Directory -Path $dirPath -Force | Out-Null
    Write-Utf8File (Join-Path $dirPath 'README.md') $topDirs[$d]
}

# 7. Create Day-1 essentials: CI workflow, .env.example, README.md, .gitignore
$ciWorkflow = @"
name: AgentKit Validate

on:
  push:
    branches: [ main, master ]
  pull_request:

jobs:
  validate:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Validate AgentKit specs, config, links, and secrets
        run: bash ./agentkit/core/scripts/validate.sh
"@
Write-Utf8File (Join-Path $ProjectRoot '.github/workflows/agentkit-validate.yml') $ciWorkflow

$envExample = @"
# Example local environment variables for $Name
# Copy to .env for local development. NEVER commit .env or real credentials.

APP_ENV=local
# DATABASE_URL=postgresql://user:changeme@localhost:5432/$Name
# API_KEY=replace-with-local-dev-key
"@
Write-Utf8File (Join-Path $ProjectRoot '.env.example') $envExample

$dirBullets = ($topDirs.Keys | ForEach-Object { "- ``$_/``" }) -join "`n"
$readme = @"
# $Name

Repository managed with **AgentKit** (Spec-Driven Development) — profile: ``$Profile``, stage: ``$Stage``.

## Structure

- ``agentkit/`` — AgentKit core standards/workflows/scripts and project specifications
$dirBullets

> Any unused areas or architecture-conditional rules are declared explicitly under ``layout:`` and ``rules.not_applicable:`` in ``agentkit/project/project.yaml``.

## Getting Started

1. Read ``AGENTS.md`` and ``agentkit/INDEX.md``.
2. Open the repo in your coding agent and run ``/project-init`` to populate ``agentkit/project/BASELINE.md``, ``agentkit/project/project.yaml``, and starter ``product/`` + ``architecture/`` docs.
3. Run ``/spec-new`` to create your first module specification.
4. Validate the repository:

``````powershell
.\agentkit\core\scripts\validate.ps1
``````
"@
Write-Utf8File (Join-Path $ProjectRoot 'README.md') $readme

$gitignore = @"
# Build outputs
target/
node_modules/
dist/
build/
.angular/

# Local secrets & environment
.env
.env.local
.env.*.local
infra/.env

# IDE & OS
.idea/
*.iml
.vscode/
.DS_Store
Thumbs.db

# Python
__pycache__/
*.py[cod]
.venv/

# AgentKit backups
.agentkit-backup/
"@
Write-Utf8File (Join-Path $ProjectRoot '.gitignore') $gitignore

# 8. Optional git initialization + initial commit
$gitStatusMsg = 'skipped (-NoGit)'
if (-not $NoGit) {
    if (Get-Command git -ErrorAction SilentlyContinue) {
        if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot '.git'))) {
            Push-Location $ProjectRoot
            try {
                & git init -b main --quiet 2>$null
                if ($LASTEXITCODE -ne 0) {
                    & git init --quiet
                }
                & git add .
                & git commit -m "chore: scaffold $Name with AgentKit v$akVersion ($Profile/$Stage)" --quiet 2>$null
                if ($LASTEXITCODE -eq 0) {
                    $gitStatusMsg = 'initialized (branch main, initial commit created)'
                } else {
                    $gitStatusMsg = 'initialized (run git commit after setting git user.name and user.email)'
                }
            } finally {
                Pop-Location
            }
        } else {
            $gitStatusMsg = 'existing .git repository preserved'
        }
    } else {
        $gitStatusMsg = 'skipped (git not found on PATH)'
    }
}

$createdDirsList = ($topDirs.Keys | ForEach-Object { "$_/" }) -join ', '
Write-Host ""
Write-Host "Created AgentKit project '$Name' at $ProjectRoot (AgentKit v$akVersion | profile=$Profile | stage=$Stage | stack=$Stack)" -ForegroundColor Cyan
Write-Host "  + agentkit/ (core/, INDEX.md, project/)" -ForegroundColor Green
Write-Host "  + $createdDirsList" -ForegroundColor Green
Write-Host "  + AGENTS.md + all tool adapters (.agents/, .claude/, .cursor/, .github/, .devin/, .windsurfrules, CLAUDE.md, GEMINI.md)" -ForegroundColor Green
Write-Host "  + .github/workflows/agentkit-validate.yml, .env.example, README.md, .gitignore" -ForegroundColor Green
if ($UiShell) {
    Write-Host "  + agentkit/project/config/ui-shell.json (Dashboard Shell enabled — run /shell to scaffold)" -ForegroundColor Green
}
Write-Host "  + git: $gitStatusMsg" -ForegroundColor Green
Write-Host ""
Write-Host "Next steps:" -ForegroundColor Yellow
Write-Host "  1. Run /project-init      -> interactively populate project.yaml, BASELINE.md, product/, and architecture/"
Write-Host "  2. Run /spec-new          -> create your first module specification in agentkit/project/specifications/"
Write-Host "  3. Build                  -> implement via TDD and validate with .\agentkit\core\scripts\validate.ps1"
