<#
.SYNOPSIS
  Validate AgentKit repository structure, specs, links, and secret hygiene.
.DESCRIPTION
  Runs static checks against an AgentKit repository (PowerShell 5.1+ compatible):
    1. Required core and project files exist.
    2. Spec files under agentkit/project/specifications/*/ have valid YAML front-matter status.
    3. Hard gate: tasks.md in Implementing requires requirements.md and design.md Approved.
    4. Required sections in requirements.md (Acceptance Criteria) and design.md (Traceability or Security).
    5. Relative markdown links under agentkit/ resolve to existing files or directories.
    6. Repository scan for likely hardcoded secrets.
  Exits 0 when no errors are found, non-zero otherwise.
.EXAMPLE
  .\agentkit\core\scripts\validate.ps1
.EXAMPLE
  .\agentkit\core\scripts\validate.ps1 -Repo C:\src\my-service
#>
[CmdletBinding()]
param(
    [string]$Repo
)
$ErrorActionPreference = 'Stop'

if (-not $Repo) { $Repo = Join-Path $PSScriptRoot '..\..\..' }
$RepoRoot = (Resolve-Path -LiteralPath $Repo).Path

$errors = New-Object System.Collections.Generic.List[string]
$warnings = New-Object System.Collections.Generic.List[string]

function Add-Err([string]$Msg)  { $errors.Add($Msg) }
function Add-Warn([string]$Msg) { $warnings.Add($Msg) }

function Get-RelativePath([string]$FullPath) {
    $rootNorm = $RepoRoot.TrimEnd('\', '/')
    if ($FullPath.StartsWith($rootNorm, [System.StringComparison]::OrdinalIgnoreCase)) {
        return $FullPath.Substring($rootNorm.Length).TrimStart('\', '/').Replace('\', '/')
    }
    return $FullPath.Replace('\', '/')
}

function Get-FrontMatterStatus([string]$Content) {
    $lines = $Content -split "`r?`n"
    if ($lines.Count -lt 3 -or $lines[0].Trim() -ne '---') { return $null }
    for ($i = 1; $i -lt $lines.Count; $i++) {
        $line = $lines[$i]
        if ($line.Trim() -eq '---') { break }
        if ($line -match '^\s*status\s*:\s*(.+)$') {
            $val = $Matches[1].Trim()
            # Strip inline YAML comment if unquoted
            if ($val -match '^"([^"]+)"') { return $Matches[1].Trim() }
            if ($val -match "^'([^']+)'") { return $Matches[1].Trim() }
            $val = ($val -replace '\s+#.*$', '').Trim()
            return $val
        }
    }
    return $null
}

Write-Host "AgentKit Validate -> $RepoRoot" -ForegroundColor Cyan

# ---------------------------------------------------------------------------
# 1. Required core and project files
# ---------------------------------------------------------------------------
$requiredFiles = @(
    'AGENTS.md',
    'agentkit/INDEX.md',
    'agentkit/core/VERSION',
    'agentkit/project/BASELINE.md',
    'agentkit/project/project.yaml'
)
$missingCore = 0
foreach ($rel in $requiredFiles) {
    $full = Join-Path $RepoRoot $rel
    if (-not (Test-Path -LiteralPath $full -PathType Leaf)) {
        Add-Err "[Required File] Missing: $rel"
        $missingCore++
    }
}
if ($missingCore -eq 0) {
    Write-Host "  [PASS] Required core/project files ($($requiredFiles.Count) checked)" -ForegroundColor Green
} else {
    Write-Host "  [FAIL] Required core/project files ($missingCore missing)" -ForegroundColor Red
}

# ---------------------------------------------------------------------------
# 2. project.yaml configuration, references & rule exception guardrails
# ---------------------------------------------------------------------------
$cfgErrorsStart = $errors.Count
$projYamlPath = Join-Path $RepoRoot 'agentkit/project/project.yaml'
$versionPath  = Join-Path $RepoRoot 'agentkit/core/VERSION'
$nonNegotiableRules = @(
    'CR-SEC-001', 'CR-SEC-002', 'CR-SDD-001', 'CR-SCOPE-001',
    'CR-VERIFY-001', 'CR-TDD-001', 'CR-TDD-002', 'CR-GIT-001', 'CR-DEP-001'
)
$allowedProfiles = @('fullstack', 'backend-api', 'frontend', 'ai-service', 'cli', 'library')
$allowedStages   = @('mvp', 'production')
$projYamlRaw = ''

if (Test-Path -LiteralPath $projYamlPath -PathType Leaf) {
    $projYamlRaw = Get-Content -LiteralPath $projYamlPath -Raw -ErrorAction SilentlyContinue
    if ($null -eq $projYamlRaw) { $projYamlRaw = '' }
    $yamlLines = $projYamlRaw -split "`r?`n"

    $coreVer = if (Test-Path -LiteralPath $versionPath -PathType Leaf) {
        ((Get-Content -LiteralPath $versionPath -TotalCount 1) -as [string]).Trim()
    } else { '' }

    $foundStage = $false
    $section = ''
    $subSection = ''
    $pendingRuleId = $null
    $pendingRuleHasReason = $false

    for ($i = 0; $i -lt $yamlLines.Count; $i++) {
        $rawLine = $yamlLines[$i]
        $trimmed = $rawLine.Trim()
        if ([string]::IsNullOrWhiteSpace($trimmed) -or $trimmed.StartsWith('#')) { continue }

        # Strip inline comment outside quotes
        $cleanLine = $rawLine -replace '\s+#.*$', ''
        $cleanTrim = $cleanLine.Trim()

        # Top-level key
        if ($cleanLine -match '^([A-Za-z0-9_-]+)\s*:\s*(.*)$') {
            # Flush pending not_applicable rule entry if any
            if ($pendingRuleId -and -not $pendingRuleHasReason) {
                Add-Err "[Config Rules] rules.not_applicable entry '$pendingRuleId' is missing a non-empty 'reason:' in agentkit/project/project.yaml"
            }
            $pendingRuleId = $null
            $pendingRuleHasReason = $false

            $key = $Matches[1]
            $val = $Matches[2].Trim().Trim('"').Trim("'")
            $section = $key
            $subSection = ''

            if ($key -eq 'stage') {
                $foundStage = $true
                if ($allowedStages -notcontains $val) {
                    Add-Err "[Config] Invalid stage '$val' in agentkit/project/project.yaml (allowed: $($allowedStages -join ', '))"
                }
            } elseif ($key -eq 'profile' -and -not [string]::IsNullOrWhiteSpace($val)) {
                if ($allowedProfiles -notcontains $val) {
                    Add-Err "[Config] Invalid profile '$val' in agentkit/project/project.yaml (allowed: $($allowedProfiles -join ', '))"
                }
            } elseif ($key -eq 'agentkit_version' -and -not [string]::IsNullOrWhiteSpace($coreVer) -and -not [string]::IsNullOrWhiteSpace($val)) {
                if ($val -ne $coreVer) {
                    Add-Warn "[Config Version] project.yaml agentkit_version='$val' differs from agentkit/core/VERSION='$coreVer'"
                }
            }
            continue
        }

        # Second-level key (2-space indent)
        if ($cleanLine -match '^  ([A-Za-z0-9_-]+)\s*:\s*(.*)$') {
            if ($pendingRuleId -and -not $pendingRuleHasReason) {
                Add-Err "[Config Rules] rules.not_applicable entry '$pendingRuleId' is missing a non-empty 'reason:' in agentkit/project/project.yaml"
            }
            $pendingRuleId = $null
            $pendingRuleHasReason = $false

            $subKey = $Matches[1]
            $subVal = $Matches[2].Trim().Trim('"').Trim("'")
            $subSection = $subKey

            if ($section -eq 'personas' -and $subKey -eq 'base' -and -not [string]::IsNullOrWhiteSpace($subVal)) {
                $refPath = Join-Path (Join-Path $RepoRoot 'agentkit') $subVal
                if (-not (Test-Path -LiteralPath $refPath -PathType Leaf)) {
                    Add-Err "[Config Path] personas.base not found: agentkit/$subVal"
                }
            }
            continue
        }

        # List items under standards.enabled or personas.active
        if (($section -eq 'standards' -and $subSection -eq 'enabled') -or ($section -eq 'personas' -and $subSection -eq 'active')) {
            if ($cleanTrim -match '^-\s+(.+)$') {
                $itemPath = $Matches[1].Trim().Trim('"').Trim("'")
                if (-not [string]::IsNullOrWhiteSpace($itemPath)) {
                    $refPath = Join-Path (Join-Path $RepoRoot 'agentkit') $itemPath
                    if (-not (Test-Path -LiteralPath $refPath -PathType Leaf)) {
                        Add-Err "[Config Path] $section.$subSection target not found: agentkit/$itemPath"
                    }
                }
            }
            continue
        }

        # Entries under rules.not_applicable
        if ($section -eq 'rules' -and $subSection -eq 'not_applicable') {
            if ($cleanTrim -match '^-\s+id\s*:\s*(.+)$') {
                if ($pendingRuleId -and -not $pendingRuleHasReason) {
                    Add-Err "[Config Rules] rules.not_applicable entry '$pendingRuleId' is missing a non-empty 'reason:' in agentkit/project/project.yaml"
                }
                $pendingRuleId = $Matches[1].Trim().Trim('"').Trim("'")
                $pendingRuleHasReason = $false
                if ($nonNegotiableRules -contains $pendingRuleId) {
                    Add-Err "[Config Rules] Non-negotiable universal rule '$pendingRuleId' cannot be marked not_applicable in agentkit/project/project.yaml"
                }
            } elseif ($pendingRuleId -and $cleanTrim -match '^reason\s*:\s*(.*)$') {
                $reasonVal = $Matches[1].Trim().Trim('"').Trim("'")
                if (-not [string]::IsNullOrWhiteSpace($reasonVal)) {
                    $pendingRuleHasReason = $true
                }
            }
            continue
        }
    }

    if ($pendingRuleId -and -not $pendingRuleHasReason) {
        Add-Err "[Config Rules] rules.not_applicable entry '$pendingRuleId' is missing a non-empty 'reason:' in agentkit/project/project.yaml"
    }
    if (-not $foundStage) {
        Add-Warn "[Config] Missing 'stage:' (mvp | production) in agentkit/project/project.yaml"
    }
}
$cfgErrCount = $errors.Count - $cfgErrorsStart
if ($cfgErrCount -eq 0) {
    Write-Host "  [PASS] project.yaml config, references & rule guardrails" -ForegroundColor Green
} else {
    Write-Host "  [FAIL] project.yaml config, references & rule guardrails ($cfgErrCount error(s))" -ForegroundColor Red
}

# ---------------------------------------------------------------------------
# 3. Specs: front-matter status, hard gate, required sections
# ---------------------------------------------------------------------------
$allowedStatuses = @('Draft', 'In Review', 'Approved', 'Implementing', 'Verified', 'Closed', 'Not Started')
$specFilesChecked = 0
$anyImplementing = $false
$specErrorsStart = $errors.Count
$specsRoot = Join-Path $RepoRoot 'agentkit/project/specifications'

if (Test-Path -LiteralPath $specsRoot -PathType Container) {
    $specDirs = Get-ChildItem -LiteralPath $specsRoot -Directory | Sort-Object Name
    foreach ($dir in $specDirs) {
        $statuses = @{}
        foreach ($name in @('requirements.md', 'design.md', 'tasks.md', 'README.md')) {
            $file = Join-Path $dir.FullName $name
            if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { continue }
            $specFilesChecked++
            $rel = Get-RelativePath $file
            $content = Get-Content -LiteralPath $file -Raw -ErrorAction Stop
            if ($null -eq $content) { $content = '' }

            $status = Get-FrontMatterStatus $content
            if ([string]::IsNullOrWhiteSpace($status)) {
                Add-Err "[Spec Status] Missing YAML front-matter 'status:' in $rel"
            } elseif ($allowedStatuses -notcontains $status) {
                Add-Err "[Spec Status] Invalid status '$status' in $rel (allowed: $($allowedStatuses -join ', '))"
            } else {
                $statuses[$name] = $status
            }

            if ($name -eq 'requirements.md') {
                if ($content -notmatch '(?im)^#{1,6}\s+.*Acceptance Criteria') {
                    Add-Err "[Spec Section] Missing 'Acceptance Criteria' heading in $rel"
                }
            }
            if ($name -eq 'design.md') {
                if ($content -notmatch '(?im)^#{1,6}\s+.*(Traceability|Security)') {
                    Add-Err "[Spec Section] Missing 'Traceability' or 'Security' heading in $rel"
                }
            }
        }

        # Hard gate check
        if ($statuses['tasks.md'] -eq 'Implementing') {
            $anyImplementing = $true
            $reqStatus = $statuses['requirements.md']
            $desStatus = $statuses['design.md']
            if ($reqStatus -ne 'Approved' -or $desStatus -ne 'Approved') {
                $rDisp = if ($reqStatus) { $reqStatus } else { 'missing' }
                $dDisp = if ($desStatus) { $desStatus } else { 'missing' }
                Add-Err "[Hard Gate] agentkit/project/specifications/$($dir.Name)/tasks.md is 'Implementing' but requirements.md='$rDisp' and design.md='$dDisp' (both must be 'Approved')"
            }
        }
    }
}
if ($anyImplementing -and ($projYamlRaw -match '<(project-name|build command|unit test command)>')) {
    Add-Warn "[Config] agentkit/project/project.yaml still contains starter placeholders while a module is Implementing"
}
$specErrCount = $errors.Count - $specErrorsStart
if ($specErrCount -eq 0) {
    Write-Host "  [PASS] Spec front-matter, gates & sections ($specFilesChecked files checked)" -ForegroundColor Green
} else {
    Write-Host "  [FAIL] Spec front-matter, gates & sections ($specErrCount error(s))" -ForegroundColor Red
}

# ---------------------------------------------------------------------------
# 3. Relative markdown links under agentkit/
# ---------------------------------------------------------------------------
$linkErrorsStart = $errors.Count
$linksChecked = 0
$agentKitDir = Join-Path $RepoRoot 'agentkit'
if (Test-Path -LiteralPath $agentKitDir -PathType Container) {
    $mdFiles = Get-ChildItem -LiteralPath $agentKitDir -Recurse -File -Filter '*.md'
    $linkRegex = [regex]'\[[^\]]*\]\(([^)]+)\)'
    foreach ($md in $mdFiles) {
        $content = Get-Content -LiteralPath $md.FullName -Raw
        if ([string]::IsNullOrEmpty($content)) { continue }

        # Strip fenced code blocks and inline code spans to avoid false positives
        $stripped = [regex]::Replace($content, '(?ms)```.*?```', '')
        $stripped = [regex]::Replace($stripped, '`[^`]*`', '')

        $matches = $linkRegex.Matches($stripped)
        foreach ($m in $matches) {
            $rawTarget = $m.Groups[1].Value.Trim()
            if ([string]::IsNullOrWhiteSpace($rawTarget)) { continue }

            # Remove optional markdown link title: path "title" or path 'title'
            if ($rawTarget -match '^<([^>]+)>') {
                $target = $Matches[1].Trim()
            } else {
                $target = ($rawTarget -split '\s+')[0].Trim()
            }

            if ($target -match '^(?i)(https?://|mailto:|tel:|data:|#)') { continue }
            # Skip angle-bracket or XXXX template placeholders like specs/<module>/requirements.md or ADR-XXXX-title.md
            if ($target -match '[<>]|XXXX') { continue }

            # Strip fragment and query string
            $cleanPath = ($target -split '[#?]')[0]
            if ([string]::IsNullOrWhiteSpace($cleanPath)) { continue }

            try { $cleanPath = [System.Uri]::UnescapeDataString($cleanPath) } catch { }

            $linksChecked++
            if ($cleanPath.StartsWith('/')) {
                $resolved = Join-Path $RepoRoot $cleanPath.TrimStart('/')
            } else {
                $resolved = Join-Path $md.DirectoryName $cleanPath
            }

            if (-not (Test-Path -LiteralPath $resolved)) {
                $relFile = Get-RelativePath $md.FullName
                Add-Err "[Broken Link] $relFile -> $target"
            }
        }
    }
}
$linkErrCount = $errors.Count - $linkErrorsStart
if ($linkErrCount -eq 0) {
    Write-Host "  [PASS] Relative markdown links ($linksChecked checked)" -ForegroundColor Green
} else {
    Write-Host "  [FAIL] Relative markdown links ($linkErrCount broken)" -ForegroundColor Red
}

# ---------------------------------------------------------------------------
# 4. Secret scan across repository
# ---------------------------------------------------------------------------
$secretErrorsStart = $errors.Count
$filesScanned = 0

$excludedDirs = @('.git', 'node_modules', 'target', '.agentkit-backup', '.scratch-install', '.scratch-test', 'dist', 'build', 'bin', 'obj')
$excludedNames = @('validate.ps1', 'validate.sh')
$excludedRelPaths = @('agentkit/core/scripts/validate.ps1', 'agentkit/core/scripts/validate.sh')
$binaryExts = @('.png', '.jpg', '.jpeg', '.gif', '.ico', '.pdf', '.zip', '.tar', '.gz', '.jar', '.war', '.class', '.exe', '.dll', '.so', '.dylib', '.woff', '.woff2', '.ttf', '.eot', '.mp4', '.mp3', '.bin')

$awsKeyRegex     = [regex]'\b(AKIA|ASIA)[0-9A-Z]{16}\b'
$privKeyRegex    = [regex]'-----BEGIN (RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----'
$ghTokenRegex    = [regex]'\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36}\b'
$genericSecRegex = [regex]'(?i)\b(api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token|password|passwd)\s*[:=]\s*["'']([^"''\r\n]{8,})["'']'
$placeholderRegex = [regex]'(?i)(example|placeholder|changeme|change[_-]?me|your[_-]|replace|dummy|fake|sample|todo|redacted|xxx+|^\*+$|^\$\{|^<.*>$|^\{\{.*\}\}$|process\.env|System\.getenv|env\[|localhost|not-a-secret|test[_-]?(pass|key|secret|token)|secret[_-]?value|my[_-]?(pass|key|secret|token))'

function Test-IsExcludedPath([string]$RelPath) {
    $parts = $RelPath.Split('/')
    foreach ($p in $parts) {
        if ($excludedDirs -contains $p) { return $true }
    }
    return $false
}

$allFiles = Get-ChildItem -LiteralPath $RepoRoot -Recurse -File -Force -ErrorAction SilentlyContinue
foreach ($f in $allFiles) {
    $rel = Get-RelativePath $f.FullName
    if (Test-IsExcludedPath $rel) { continue }
    if ($excludedNames -contains $f.Name -or $excludedRelPaths -contains $rel) { continue }
    if ($binaryExts -contains $f.Extension.ToLowerInvariant()) { continue }
    if ($f.Length -gt 2MB) { continue }

    $filesScanned++
    $lines = @(Get-Content -LiteralPath $f.FullName -ErrorAction SilentlyContinue)
    if ($lines.Count -eq 0) { continue }

    $isDocOrTemplate = ($f.Extension -ieq '.md') -or ($rel -like 'agentkit/core/scripts/templates/*')

    for ($i = 0; $i -lt $lines.Count; $i++) {
        $line = $lines[$i]
        $lineNum = $i + 1

        $awsMatch = $awsKeyRegex.Match($line)
        if ($awsMatch.Success -and $awsMatch.Value -ne 'AKIAIOSFODNN7EXAMPLE') {
            Add-Err "[Secret] Possible AWS key in ${rel}:${lineNum}"
        }

        if ($privKeyRegex.IsMatch($line)) {
            if (-not ($isDocOrTemplate -and $line -match '(?i)(example|placeholder|redacted|pattern|regex|detect)')) {
                Add-Err "[Secret] Private key header in ${rel}:${lineNum}"
            }
        }

        if ($ghTokenRegex.IsMatch($line)) {
            Add-Err "[Secret] Possible GitHub token in ${rel}:${lineNum}"
        }

        if (-not $isDocOrTemplate) {
            $gm = $genericSecRegex.Match($line)
            if ($gm.Success) {
                $val = $gm.Groups[2].Value
                if (-not $placeholderRegex.IsMatch($val)) {
                    Add-Err "[Secret] Possible hardcoded $($gm.Groups[1].Value) in ${rel}:${lineNum}"
                }
            }
        }
    }
}
$secretErrCount = $errors.Count - $secretErrorsStart
if ($secretErrCount -eq 0) {
    Write-Host "  [PASS] Secret scan ($filesScanned files scanned)" -ForegroundColor Green
} else {
    Write-Host "  [FAIL] Secret scan ($secretErrCount finding(s))" -ForegroundColor Red
}

# ---------------------------------------------------------------------------
# 6. Optional Dashboard Shell config (agentkit/project/config/ui-shell.json)
# ---------------------------------------------------------------------------
$uiShellPath = Join-Path $RepoRoot 'agentkit/project/config/ui-shell.json'
if (Test-Path -LiteralPath $uiShellPath -PathType Leaf) {
    $uiErrorsStart = $errors.Count
    $uiRel = 'agentkit/project/config/ui-shell.json'
    try {
        $uiRaw = Get-Content -LiteralPath $uiShellPath -Raw
        $uiCfg = $uiRaw | ConvertFrom-Json
        if ($null -eq $uiCfg.PSObject.Properties['enabled'] -or -not ($uiCfg.enabled -is [bool])) {
            Add-Err "[UI Shell] $uiRel -> 'enabled' must be a boolean (true or false)"
        }
        $seenRoutes = @{}
        function Test-UiMenuItems($items) {
            foreach ($item in @($items)) {
                if ($null -eq $item) { continue }
                if ($null -ne $item.PSObject.Properties['requiredFeature'] -and $null -ne $item.requiredFeature) {
                    if (-not ($item.requiredFeature -is [string]) -or [string]::IsNullOrWhiteSpace($item.requiredFeature)) {
                        Add-Err "[UI Shell] $uiRel -> menu item '$($item.id)' has non-string or empty requiredFeature"
                    }
                }
                if ($null -ne $item.PSObject.Properties['route'] -and $null -ne $item.route) {
                    $rt = [string]$item.route
                    if ($seenRoutes.ContainsKey($rt)) {
                        Add-Err "[UI Shell] $uiRel -> duplicate menu route '$rt'"
                    } else {
                        $seenRoutes[$rt] = $true
                    }
                }
                if ($null -ne $item.PSObject.Properties['children'] -and $null -ne $item.children) {
                    Test-UiMenuItems $item.children
                }
            }
        }
        if ($null -ne $uiCfg.PSObject.Properties['menu'] -and $null -ne $uiCfg.menu) {
            Test-UiMenuItems $uiCfg.menu
        }
    } catch {
        Add-Err "[UI Shell] $uiRel -> invalid JSON: $($_.Exception.Message)"
    }
    $uiErrCount = $errors.Count - $uiErrorsStart
    if ($uiErrCount -eq 0) {
        Write-Host "  [PASS] Dashboard Shell config ($uiRel)" -ForegroundColor Green
    } else {
        Write-Host "  [FAIL] Dashboard Shell config ($uiErrCount error(s))" -ForegroundColor Red
    }
}

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
Write-Host ""
if ($warnings.Count -gt 0) {
    Write-Host "Warnings ($($warnings.Count)):" -ForegroundColor Yellow
    foreach ($w in $warnings) { Write-Host "  ! $w" -ForegroundColor Yellow }
}
if ($errors.Count -gt 0) {
    Write-Host "Errors ($($errors.Count)):" -ForegroundColor Red
    foreach ($e in $errors) { Write-Host "  x $e" -ForegroundColor Red }
    Write-Host ""
    Write-Host "Validation FAILED with $($errors.Count) error(s)." -ForegroundColor Red
    exit 1
} else {
    Write-Host "Validation PASSED (0 errors, $($warnings.Count) warning(s))." -ForegroundColor Green
    exit 0
}
