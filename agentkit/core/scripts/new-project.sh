#!/usr/bin/env bash
# Scaffold a brand-new AgentKit-enabled project repository.
# Usage: ./agentkit/core/scripts/new-project.sh --name <ProjectName> --target <ParentDir> [--profile <profile>] [--stage <mvp|production>] [--stack <stack>] [--no-git] [--force]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_ROOT="$(cd "${SCRIPT_DIR}/../../.." && pwd)"

NAME=""
TARGET=""
PROFILE="fullstack"
STAGE="mvp"
STACK="custom"
UI_SHELL=0
NO_GIT=0
FORCE=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    -n|--name)
      NAME="${2:-}"
      shift 2
      ;;
    -t|--target)
      TARGET="${2:-}"
      shift 2
      ;;
    -p|--profile)
      PROFILE="${2:-}"
      shift 2
      ;;
    --stage)
      STAGE="${2:-}"
      shift 2
      ;;
    --stack)
      STACK="${2:-}"
      shift 2
      ;;
    --ui-shell)
      UI_SHELL=1
      shift
      ;;
    --no-git)
      NO_GIT=1
      shift
      ;;
    -f|--force)
      FORCE=1
      shift
      ;;
    -h|--help)
      echo "Usage: $0 --name <ProjectName> --target <ParentDir> [--profile <profile>] [--stage <mvp|production>] [--stack <stack>] [--no-git] [--force]"
      echo "  -n, --name <name>        New project name (e.g. options-copilot)"
      echo "  -t, --target <dir>       Parent directory where <name>/ will be created"
      echo "  -p, --profile <profile>  fullstack | backend-api | frontend | ai-service | cli | library (default: fullstack)"
      echo "      --stage <stage>      mvp | production (default: mvp)"
      echo "      --stack <stack>      custom | java-spring | java-angular | ts-node | angular | python (default: custom)"
      echo "      --no-git             Skip git init and initial commit"
      echo "  -f, --force              Allow overwriting an existing non-empty target directory"
      exit 0
      ;;
    -*)
      echo "Unknown option: $1" >&2
      exit 1
      ;;
    *)
      if [[ -z "$NAME" ]]; then
        NAME="$1"
      elif [[ -z "$TARGET" ]]; then
        TARGET="$1"
      else
        echo "Unexpected argument: $1" >&2
        exit 1
      fi
      shift
      ;;
  esac
done

if [[ -z "$NAME" || -z "$TARGET" ]]; then
  echo "Error: both --name and --target are required." >&2
  echo "Usage: $0 --name <ProjectName> --target <ParentDir> [--profile <profile>] [--stage <mvp|production>] [--stack <stack>] [--no-git] [--force]" >&2
  exit 1
fi

case "$PROFILE" in
  fullstack|backend-api|frontend|ai-service|cli|library) ;;
  *) echo "Error: Invalid --profile '${PROFILE}'. Allowed: fullstack, backend-api, frontend, ai-service, cli, library." >&2; exit 1 ;;
esac

case "$STAGE" in
  mvp|production) ;;
  *) echo "Error: Invalid --stage '${STAGE}'. Allowed: mvp, production." >&2; exit 1 ;;
esac

case "$STACK" in
  custom|java-spring|java-angular|ts-node|angular|python) ;;
  *) echo "Error: Invalid --stack '${STACK}'. Allowed: custom, java-spring, java-angular, ts-node, angular, python." >&2; exit 1 ;;
esac

if [[ "$NAME" == *"/"* || "$NAME" == *"\\"* || "$NAME" == *".."* ]]; then
  echo "Error: Invalid project name '${NAME}'. Use a simple folder name (e.g. options-copilot)." >&2
  exit 1
fi

mkdir -p "$TARGET"
PARENT_ROOT="$(cd "$TARGET" && pwd)"
PROJECT_ROOT="${PARENT_ROOT}/${NAME}"

if [[ "${PROJECT_ROOT%/}" == "${SOURCE_ROOT%/}" ]]; then
  echo "Error: New project path must differ from the source AgentKit repository." >&2
  exit 1
fi

if [[ -d "$PROJECT_ROOT" && "$FORCE" -eq 0 ]]; then
  if [[ -n "$(ls -A "$PROJECT_ROOT" 2>/dev/null)" ]]; then
    echo "Error: Target project directory already exists and is not empty: ${PROJECT_ROOT} (use --force to overwrite)." >&2
    exit 1
  fi
fi

get_version() {
  local root="$1"
  for rel in "agentkit/core/VERSION" "agentkit/VERSION" "VERSION"; do
    if [[ -f "${root}/${rel}" ]]; then
      head -n 1 "${root}/${rel}" | tr -d '\r' | xargs
      return
    fi
  done
  echo "(none)"
}

copy_path() {
  local src="$1" dst="$2"
  [[ -e "$src" ]] || return 1
  mkdir -p "$(dirname "$dst")"
  if [[ -d "$src" ]]; then
    rm -rf "$dst"
    cp -R "$src" "$dst"
  else
    cp "$src" "$dst"
  fi
  return 0
}

copy_item() {
  local src_root="$1" dst_root="$2" rel="$3"
  copy_path "${src_root}/${rel}" "${dst_root}/${rel}"
}

AK_VERSION="$(get_version "$SOURCE_ROOT")"
mkdir -p "$PROJECT_ROOT"

ROOT_FILES=(
  "AGENTS.md"
  "CLAUDE.md"
  "GEMINI.md"
  ".windsurfrules"
  ".github/copilot-instructions.md"
  ".devin/knowledge.md"
)
ROOT_DIRS=(
  ".agents/rules"
  ".cursor/rules"
)
COMMAND_DIRS=(
  ".agents/workflows"
  ".claude/commands"
)

# 1. Copy AgentKit core, INDEX.md, AGENTS.md, and rule adapters
ITEMS=("agentkit/core" "agentkit/INDEX.md" "${ROOT_FILES[@]}" "${ROOT_DIRS[@]}")
for rel in "${ITEMS[@]}"; do
  copy_item "$SOURCE_ROOT" "$PROJECT_ROOT" "$rel" || true
done

# 2. Populate slash-command adapters from agentkit/core/commands
COMMANDS_SRC="${SOURCE_ROOT}/agentkit/core/commands"
for cmd_dir in "${COMMAND_DIRS[@]}"; do
  if [[ -d "$COMMANDS_SRC" ]]; then
    src="$COMMANDS_SRC"
  else
    src="${SOURCE_ROOT}/${cmd_dir}"
  fi
  copy_path "$src" "${PROJECT_ROOT}/${cmd_dir}" || true
done

# 3. Profile layout & directories
CREATED_DIRS=()
LAYOUT_YAML=""
NA_YAML="  not_applicable: []"

case "$PROFILE" in
  fullstack)
    CREATED_DIRS=(backend frontend infra contracts)
    LAYOUT_YAML=$(cat <<'EOF'
  backend: backend/
  frontend: frontend/
  infra: infra/
  contracts: contracts/
EOF
)
    ;;
  backend-api)
    CREATED_DIRS=(backend infra contracts)
    LAYOUT_YAML=$(cat <<'EOF'
  backend: backend/
  frontend: not_applicable   # Headless backend API repository
  infra: infra/
  contracts: contracts/
EOF
)
    ;;
  frontend)
    CREATED_DIRS=(frontend infra)
    LAYOUT_YAML=$(cat <<'EOF'
  backend: not_applicable    # Frontend-only repository
  frontend: frontend/
  infra: infra/
  contracts: not_applicable  # Consumes external API contracts
EOF
)
    NA_YAML=$(cat <<'EOF'
  not_applicable:
    - id: CR-OUTBOX-001
      reason: "Frontend-only repository with no database/broker transactional outbox"
EOF
)
    ;;
  ai-service)
    CREATED_DIRS=(backend ai infra contracts)
    LAYOUT_YAML=$(cat <<'EOF'
  backend: backend/
  ai: ai/
  frontend: not_applicable   # Headless AI service repository
  infra: infra/
  contracts: contracts/
EOF
)
    ;;
  cli)
    CREATED_DIRS=(src tests)
    LAYOUT_YAML=$(cat <<'EOF'
  src: src/
  tests: tests/
  backend: not_applicable    # Standalone CLI repository
  frontend: not_applicable   # Standalone CLI repository
  infra: not_applicable      # Packaged CLI; no server infrastructure
  contracts: not_applicable  # No external API/event contracts
EOF
)
    NA_YAML=$(cat <<'EOF'
  not_applicable:
    - id: CR-OUTBOX-001
      reason: "Standalone CLI repository; no database/broker transactional outbox"
    - id: CR-API-001
      reason: "Standalone CLI repository; no HTTP/RPC API surface"
EOF
)
    ;;
  library)
    CREATED_DIRS=(src tests)
    LAYOUT_YAML=$(cat <<'EOF'
  src: src/
  tests: tests/
  backend: not_applicable    # Reusable library package
  frontend: not_applicable   # Reusable library package
  infra: not_applicable      # Packaged library; no server infrastructure
  contracts: not_applicable  # Public API is defined by package exports
EOF
)
    NA_YAML=$(cat <<'EOF'
  not_applicable:
    - id: CR-OUTBOX-001
      reason: "Reusable library package; no database/broker transactional outbox"
    - id: CR-API-001
      reason: "Reusable library package; no HTTP/RPC API surface"
EOF
)
    ;;
esac

# 4. Stack defaults
STK_LANG="<e.g. Java 21 / TypeScript / Python 3.12>"
STK_BE="<e.g. Spring Boot 3.x / FastAPI / Express / none>"
STK_FE="<e.g. Angular / React / none>"
STK_DB="<e.g. PostgreSQL / none>"
STK_MSG="<e.g. Apache Kafka / none>"
STK_BUILD="<e.g. Maven / Gradle / npm / uv>"
STANDARDS=("core/standards/standard-testing.md" "core/standards/standard-security.md" "core/standards/standard-documentation.md")
PERSONAS=("core/personas/persona-product-owner.md" "core/personas/persona-ddd-architect.md" "core/personas/persona-security-engineer.md")

case "$STACK" in
  java-spring)
    STK_LANG="Java 21"; STK_BE="Spring Boot 3.x"; STK_FE="none"; STK_DB="PostgreSQL"; STK_MSG="Apache Kafka"; STK_BUILD="Maven"
    STANDARDS=("core/standards/standard-java.md" "core/standards/standard-spring-boot.md" "core/standards/standard-rest-api.md" "core/standards/standard-postgresql.md" "core/standards/standard-testing.md" "core/standards/standard-security.md" "core/standards/standard-api-security.md" "core/standards/standard-documentation.md")
    PERSONAS=("core/personas/persona-product-owner.md" "core/personas/persona-ddd-architect.md" "core/personas/persona-backend-engineer.md" "core/personas/persona-security-engineer.md" "core/personas/persona-qa-engineer.md")
    ;;
  java-angular)
    STK_LANG="Java 21 / TypeScript"; STK_BE="Spring Boot 3.x"; STK_FE="Angular"; STK_DB="PostgreSQL"; STK_MSG="Apache Kafka"; STK_BUILD="Maven / npm"
    STANDARDS=("core/standards/standard-java.md" "core/standards/standard-spring-boot.md" "core/standards/standard-angular.md" "core/standards/standard-rest-api.md" "core/standards/standard-postgresql.md" "core/standards/standard-testing.md" "core/standards/standard-security.md" "core/standards/standard-api-security.md" "core/standards/standard-documentation.md")
    PERSONAS=("core/personas/persona-product-owner.md" "core/personas/persona-ddd-architect.md" "core/personas/persona-backend-engineer.md" "core/personas/persona-frontend-engineer.md" "core/personas/persona-security-engineer.md" "core/personas/persona-qa-engineer.md")
    ;;
  ts-node)
    STK_LANG="TypeScript"; STK_BE="Node.js"; STK_FE="none"; STK_DB="PostgreSQL"; STK_MSG="none"; STK_BUILD="npm"
    STANDARDS=("core/standards/standard-rest-api.md" "core/standards/standard-testing.md" "core/standards/standard-security.md" "core/standards/standard-api-security.md" "core/standards/standard-documentation.md")
    PERSONAS=("core/personas/persona-product-owner.md" "core/personas/persona-backend-engineer.md" "core/personas/persona-security-engineer.md" "core/personas/persona-qa-engineer.md")
    ;;
  angular)
    STK_LANG="TypeScript"; STK_BE="none"; STK_FE="Angular"; STK_DB="none"; STK_MSG="none"; STK_BUILD="npm"
    STANDARDS=("core/standards/standard-angular.md" "core/standards/standard-testing.md" "core/standards/standard-security.md" "core/standards/standard-documentation.md")
    PERSONAS=("core/personas/persona-product-owner.md" "core/personas/persona-frontend-engineer.md" "core/personas/persona-security-engineer.md" "core/personas/persona-qa-engineer.md")
    ;;
  python)
    STK_LANG="Python 3.12"; STK_BE="FastAPI"; STK_FE="none"; STK_DB="PostgreSQL"; STK_MSG="none"; STK_BUILD="uv"
    STANDARDS=("core/standards/standard-rest-api.md" "core/standards/standard-testing.md" "core/standards/standard-security.md" "core/standards/standard-api-security.md" "core/standards/standard-documentation.md")
    PERSONAS=("core/personas/persona-product-owner.md" "core/personas/persona-backend-engineer.md" "core/personas/persona-security-engineer.md" "core/personas/persona-qa-engineer.md")
    ;;
esac

if [[ "$PROFILE" == "ai-service" ]]; then
  STANDARDS+=("core/standards/standard-ai-security.md")
  PERSONAS+=("core/personas/persona-ai-engineer.md")
fi

# 5. Scaffold agentkit/project/
TPL_DIR="${SCRIPT_DIR}/templates/project"
PROJ_DIR="${PROJECT_ROOT}/agentkit/project"

for d in architecture product specifications guides personas adr security rules; do
  mkdir -p "${PROJ_DIR}/${d}"
  if [[ "$d" != "specifications" ]]; then
    : > "${PROJ_DIR}/${d}/.gitkeep"
  fi
done

ESCAPED_NAME="$(printf '%s\n' "$NAME" | sed 's/[&/\]/\\&/g')"
sed "s/<Project Name>/${ESCAPED_NAME}/g" "${TPL_DIR}/BASELINE.md" > "${PROJ_DIR}/BASELINE.md"
cp "${TPL_DIR}/specs-README.md" "${PROJ_DIR}/specifications/README.md"

STANDARDS_YAML=""
for s in "${STANDARDS[@]}"; do
  STANDARDS_YAML="${STANDARDS_YAML}    - ${s}"$'\n'
done
STANDARDS_YAML="${STANDARDS_YAML%$'\n'}"

PERSONAS_YAML=""
for p in "${PERSONAS[@]}"; do
  PERSONAS_YAML="${PERSONAS_YAML}    - ${p}"$'\n'
done
PERSONAS_YAML="${PERSONAS_YAML%$'\n'}"

cat > "${PROJ_DIR}/project.yaml" <<EOF
# AgentKit project configuration
# Authoritative state: agentkit/project/BASELINE.md
name: ${NAME}
description: <short project description>
version: 0.1.0
agentkit_version: ${AK_VERSION}

# Archetype & delivery stage
profile: ${PROFILE}          # fullstack | backend-api | frontend | ai-service | cli | library
stage: ${STAGE}                  # mvp | production (see core/workflows/sdd-lifecycle.md)

# Top-level repository layout.
# Mark unused areas as "not_applicable" with a short comment explaining why.
layout:
${LAYOUT_YAML}

stack:
  language: ${STK_LANG}
  backend_framework: ${STK_BE}
  frontend: ${STK_FE}
  database: ${STK_DB}
  messaging: ${STK_MSG}
  build: ${STK_BUILD}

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
${STANDARDS_YAML}

personas:
  base: core/personas/persona-base.md
  active:
${PERSONAS_YAML}

rules:
  core: core/rules/
  project: project/rules/
  # Declare conditional core rules that do not apply to this repository (reason is required).
  # Non-negotiable universal rules (CR-SEC-001, CR-SEC-002, CR-SDD-001, CR-SCOPE-001,
  # CR-VERIFY-001, CR-TDD-001, CR-TDD-002, CR-GIT-001, CR-DEP-001) may NEVER be disabled.
${NA_YAML}

locked_paths:
  - agentkit/project/architecture/**
  - agentkit/project/BASELINE.md

modules:
  # TODO: Register modules as they are planned.
  # - { id: M01, name: Example Module, path: specifications/M01-example, status: "Not Started" }
EOF

if [[ "$UI_SHELL" -eq 1 && -f "${TPL_DIR}/ui-shell.json" ]]; then
  mkdir -p "${PROJ_DIR}/config"
  sed "s/{{PROJECT_NAME}}/${ESCAPED_NAME}/g" "${TPL_DIR}/ui-shell.json" > "${PROJ_DIR}/config/ui-shell.json"
fi

# 6. Create top-level engineering directories for profile
DIR_BULLETS=""
for d in "${CREATED_DIRS[@]}"; do
  mkdir -p "${PROJECT_ROOT}/${d}"
  printf "# %s\n\n%s directory for %s.\n" "$d" "$d" "$NAME" > "${PROJECT_ROOT}/${d}/README.md"
  DIR_BULLETS="${DIR_BULLETS}- \`${d}/\`"$'\n'
done
DIR_BULLETS="${DIR_BULLETS%$'\n'}"

# 7. Create Day-1 essentials: CI workflow, .env.example, README.md, .gitignore
mkdir -p "${PROJECT_ROOT}/.github/workflows"
cat > "${PROJECT_ROOT}/.github/workflows/agentkit-validate.yml" <<'EOF'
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
EOF

cat > "${PROJECT_ROOT}/.env.example" <<EOF
# Example local environment variables for ${NAME}
# Copy to .env for local development. NEVER commit .env or real credentials.

APP_ENV=local
# DATABASE_URL=postgresql://user:changeme@localhost:5432/${NAME}
# API_KEY=replace-with-local-dev-key
EOF

cat > "${PROJECT_ROOT}/README.md" <<EOF
# ${NAME}

Repository managed with **AgentKit** (Spec-Driven Development) — profile: \`${PROFILE}\`, stage: \`${STAGE}\`.

## Structure

- \`agentkit/\` — AgentKit core standards/workflows/scripts and project specifications
${DIR_BULLETS}

> Any unused areas or architecture-conditional rules are declared explicitly under \`layout:\` and \`rules.not_applicable:\` in \`agentkit/project/project.yaml\`.

## Getting Started

1. Read \`AGENTS.md\` and \`agentkit/INDEX.md\`.
2. Open the repo in your coding agent and run \`/project-init\` to populate \`agentkit/project/BASELINE.md\`, \`agentkit/project/project.yaml\`, and starter \`product/\` + \`architecture/\` docs.
3. Run \`/spec-new\` to create your first module specification.
4. Validate the repository:

\`\`\`bash
./agentkit/core/scripts/validate.sh
\`\`\`
EOF

cat > "${PROJECT_ROOT}/.gitignore" <<'EOF'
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
EOF

# 8. Optional git initialization + initial commit
GIT_MSG="skipped (--no-git)"
if [[ "$NO_GIT" -eq 0 ]]; then
  if command -v git >/dev/null 2>&1; then
    if [[ ! -d "${PROJECT_ROOT}/.git" ]]; then
      (
        cd "$PROJECT_ROOT"
        git init -b main --quiet 2>/dev/null || git init --quiet
        git add .
        if git commit -m "chore: scaffold ${NAME} with AgentKit v${AK_VERSION} (${PROFILE}/${STAGE})" --quiet 2>/dev/null; then
          exit 0
        else
          exit 2
        fi
      ) && GIT_MSG="initialized (branch main, initial commit created)" || GIT_MSG="initialized (run git commit after setting git user.name and user.email)"
    else
      GIT_MSG="existing .git repository preserved"
    fi
  else
    GIT_MSG="skipped (git not found on PATH)"
  fi
fi

echo ""
echo "Created AgentKit project '${NAME}' at ${PROJECT_ROOT} (AgentKit v${AK_VERSION} | profile=${PROFILE} | stage=${STAGE} | stack=${STACK})"
echo "  + agentkit/ (core/, INDEX.md, project/)"
echo "  + ${CREATED_DIRS[*]}"
echo "  + AGENTS.md + all tool adapters (.agents/, .claude/, .cursor/, .github/, .devin/, .windsurfrules, CLAUDE.md, GEMINI.md)"
echo "  + .github/workflows/agentkit-validate.yml, .env.example, README.md, .gitignore"
echo "  + git: ${GIT_MSG}"
echo ""
echo "Next steps:"
echo "  1. Run /project-init      -> interactively populate project.yaml, BASELINE.md, product/, and architecture/"
echo "  2. Run /spec-new          -> create your first module specification in agentkit/project/specifications/"
echo "  3. Build                  -> implement via TDD and validate with ./agentkit/core/scripts/validate.sh"
