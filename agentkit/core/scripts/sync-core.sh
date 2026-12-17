#!/usr/bin/env bash
# Pull AgentKit core, AGENTS.md, and adapters from the central repo.
# Usage: ./agentkit/core/scripts/sync-core.sh <source-path-or-git-url> [--repo <repo-dir>]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ARG=""
SOURCE=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    -s|--source)
      SOURCE="${2:-}"
      shift 2
      ;;
    -r|--repo)
      REPO_ARG="${2:-}"
      shift 2
      ;;
    -h|--help)
      echo "Usage: $0 <source-path-or-git-url> [--repo <repo-dir>]"
      echo "  -s, --source <src>  Local path or git URL of central AgentKit repo"
      echo "  -r, --repo <dir>    Target repository (defaults to current repo root)"
      exit 0
      ;;
    -*)
      echo "Unknown option: $1" >&2
      exit 1
      ;;
    *)
      if [[ -z "$SOURCE" ]]; then
        SOURCE="$1"
      else
        echo "Unexpected argument: $1" >&2
        exit 1
      fi
      shift
      ;;
  esac
done

if [[ -z "$SOURCE" ]]; then
  echo "Error: source path or git URL is required." >&2
  exit 1
fi

if [[ -z "$REPO_ARG" ]]; then
  REPO_ROOT="$(cd "${SCRIPT_DIR}/../../.." && pwd)"
else
  REPO_ROOT="$(cd "$REPO_ARG" && pwd)"
fi

TMP_DIR=""
cleanup() {
  if [[ -n "$TMP_DIR" && -d "$TMP_DIR" ]]; then
    rm -rf "$TMP_DIR"
  fi
}
trap cleanup EXIT

if [[ "$SOURCE" =~ ^(https?://|git@|ssh://|git://) ]] || [[ "$SOURCE" == *.git && ! -e "$SOURCE" ]]; then
  if ! command -v git >/dev/null 2>&1; then
    echo "Error: git is required for URL sources." >&2
    exit 1
  fi
  TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/agentkit-sync.XXXXXX")"
  git clone --depth 1 --quiet "$SOURCE" "$TMP_DIR"
  SRC_ROOT="$TMP_DIR"
else
  SRC_ROOT="$(cd "$SOURCE" && pwd)"
fi

if [[ ! -d "${SRC_ROOT}/agentkit/core" ]]; then
  echo "Error: Source has no agentkit/core: ${SRC_ROOT}" >&2
  exit 1
fi

if [[ "${SRC_ROOT%/}" == "${REPO_ROOT%/}" ]]; then
  echo "Error: Source and target are the same repository." >&2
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

OLD_VER="$(get_version "$REPO_ROOT")"
NEW_VER="$(get_version "$SRC_ROOT")"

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
BACKUP_ITEMS=("${ITEMS[@]}" "${COMMAND_DIRS[@]}")

STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP="${REPO_ROOT}/.agentkit-backup/${STAMP}"

for rel in "${BACKUP_ITEMS[@]}"; do
  if [[ -e "${REPO_ROOT}/${rel}" ]]; then
    copy_item "$REPO_ROOT" "$BACKUP" "$rel" || true
  fi
done

UPDATED=()
for rel in "${ITEMS[@]}"; do
  # Defensive: never touch agentkit/project
  [[ "$rel" == agentkit/project* ]] && continue
  if copy_item "$SRC_ROOT" "$REPO_ROOT" "$rel"; then
    UPDATED+=("$rel")
  fi
done

COMMANDS_SRC="${SRC_ROOT}/agentkit/core/commands"
for cmd_dir in "${COMMAND_DIRS[@]}"; do
  if [[ -d "$COMMANDS_SRC" ]]; then
    src="$COMMANDS_SRC"
  else
    src="${SRC_ROOT}/${cmd_dir}"
  fi
  if copy_path "$src" "${REPO_ROOT}/${cmd_dir}"; then
    UPDATED+=("$cmd_dir")
  fi
done

echo "AgentKit core sync: VERSION ${OLD_VER} -> ${NEW_VER}"
echo "Backup: ${BACKUP}"
for x in "${UPDATED[@]}"; do echo "  ~ $x"; done
PROJ_YAML="${REPO_ROOT}/agentkit/project/project.yaml"
if [[ -f "$PROJ_YAML" ]]; then
  DECLARED_VER="$(awk '/^agentkit_version[[:space:]]*:/ { sub(/^agentkit_version[[:space:]]*:[[:space:]]*/, ""); sub(/[[:space:]]+#.*$/, ""); gsub(/["'\''\r[:space:]]/, ""); print; exit }' "$PROJ_YAML")"
  if [[ -n "$DECLARED_VER" && "$DECLARED_VER" != "$NEW_VER" ]]; then
    echo "Note: agentkit/project/project.yaml still declares agentkit_version: ${DECLARED_VER} (core is now ${NEW_VER}). Update it when ready."
  fi
fi
echo "agentkit/project/ untouched. Run agentkit/core/scripts/validate.sh next."
