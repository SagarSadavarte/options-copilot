#!/usr/bin/env bash
# Install AgentKit into a target repository.
# Usage: ./agentkit/core/scripts/install.sh <target-dir> [--force]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_ROOT="$(cd "${SCRIPT_DIR}/../../.." && pwd)"

TARGET=""
FORCE=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    -t|--target)
      TARGET="${2:-}"
      shift 2
      ;;
    -f|--force)
      FORCE=1
      shift
      ;;
    -h|--help)
      echo "Usage: $0 <target-dir> [--force]"
      echo "  -t, --target <dir>  Target repository path"
      echo "  -f, --force         Overwrite existing core/adapter files (never overwrites agentkit/project/)"
      exit 0
      ;;
    -*)
      echo "Unknown option: $1" >&2
      exit 1
      ;;
    *)
      if [[ -z "$TARGET" ]]; then
        TARGET="$1"
      else
        echo "Unexpected argument: $1" >&2
        exit 1
      fi
      shift
      ;;
  esac
done

if [[ -z "$TARGET" ]]; then
  echo "Error: target directory is required. Usage: $0 <target-dir> [--force]" >&2
  exit 1
fi

mkdir -p "$TARGET"
TARGET_ROOT="$(cd "$TARGET" && pwd)"

if [[ "${TARGET_ROOT%/}" == "${SOURCE_ROOT%/}" ]]; then
  echo "Error: Target must differ from the source repository." >&2
  exit 1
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

ITEMS=("agentkit/core" "agentkit/INDEX.md" "${ROOT_FILES[@]}" "${ROOT_DIRS[@]}")

COPIED=()
SKIPPED=()
CREATED=()
KEPT=()

for rel in "${ITEMS[@]}"; do
  [[ -e "${SOURCE_ROOT}/${rel}" ]] || continue
  if [[ -e "${TARGET_ROOT}/${rel}" && "$FORCE" -eq 0 ]]; then
    SKIPPED+=("$rel")
    continue
  fi
  if copy_item "$SOURCE_ROOT" "$TARGET_ROOT" "$rel"; then
    COPIED+=("$rel")
  fi
done

# Populate slash-command adapters from agentkit/core/commands
COMMANDS_SRC="${SOURCE_ROOT}/agentkit/core/commands"
for cmd_dir in "${COMMAND_DIRS[@]}"; do
  if [[ -d "$COMMANDS_SRC" ]]; then
    src="$COMMANDS_SRC"
  else
    src="${SOURCE_ROOT}/${cmd_dir}"
  fi
  [[ -e "$src" ]] || continue
  dst="${TARGET_ROOT}/${cmd_dir}"
  if [[ -e "$dst" && "$FORCE" -eq 0 ]]; then
    SKIPPED+=("$cmd_dir")
    continue
  fi
  if copy_path "$src" "$dst"; then
    COPIED+=("$cmd_dir")
  fi
done

# Scaffold project skeleton (never overwrite existing project files).
TPL_DIR="${SCRIPT_DIR}/templates/project"
PROJ_DIR="${TARGET_ROOT}/agentkit/project"

for d in architecture product specifications guides personas adr security rules; do
  if [[ ! -d "${PROJ_DIR}/${d}" ]]; then
    mkdir -p "${PROJ_DIR}/${d}"
    if [[ "$d" != "specifications" ]]; then
      : > "${PROJ_DIR}/${d}/.gitkeep"
    fi
    CREATED+=("agentkit/project/${d}/")
  fi
done

scaffold_file() {
  local dst_rel="$1" tpl_name="$2"
  local dst="${PROJ_DIR}/${dst_rel}"
  if [[ -f "$dst" ]]; then
    KEPT+=("agentkit/project/${dst_rel}")
  else
    cp "${TPL_DIR}/${tpl_name}" "$dst"
    CREATED+=("agentkit/project/${dst_rel}")
  fi
}

scaffold_file "BASELINE.md" "BASELINE.md"
scaffold_file "project.yaml" "project.yaml"
scaffold_file "specifications/README.md" "specs-README.md"

echo "AgentKit install -> ${TARGET_ROOT} (version $(get_version "$SOURCE_ROOT"))"
echo "Copied   (${#COPIED[@]}):"
for x in "${COPIED[@]}"; do echo "  + $x"; done
echo "Skipped  (${#SKIPPED[@]}) [exists; use --force]:"
for x in "${SKIPPED[@]}"; do echo "  = $x"; done
echo "Scaffold (${#CREATED[@]}):"
for x in "${CREATED[@]}"; do echo "  + $x"; done
echo "Kept project files (${#KEPT[@]}):"
for x in "${KEPT[@]}"; do echo "  = $x"; done
echo "Next: fill in agentkit/project/BASELINE.md and project.yaml, then run agentkit/core/scripts/validate.sh."
