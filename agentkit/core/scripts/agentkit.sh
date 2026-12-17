#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CORE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

show_usage() {
  local ver="unknown"
  if [[ -f "$CORE_DIR/VERSION" ]]; then
    ver="$(tr -d '[:space:]' < "$CORE_DIR/VERSION")"
  fi
  cat <<EOF
AgentKit CLI v$ver

Usage:
  agentkit new <name> [targetDir] [--profile <p>] [--stage <s>] [--stack <st>] [--ui-shell] [--no-git] [--force]
                                              Create a new AgentKit-governed project
  agentkit install <targetDir> [--force]      Install AgentKit into an existing repository
  agentkit sync <source> [targetRepo]         Sync AgentKit core/ + adapters from a local path or git URL
  agentkit validate [targetRepo]              Validate config, specs, SDD gates, links, and secrets
  agentkit version                            Print AgentKit Core version
  agentkit help                               Show this help message

Profiles: fullstack (default), backend-api, frontend, ai-service, cli, library
Stages:   mvp (default), production
Stacks:   custom (default), java-spring, java-angular, ts-node, angular, python
EOF
}

CMD="${1:-help}"
shift || true

case "$CMD" in
  new)
    NAME="${1:-}"
    if [[ -z "$NAME" ]]; then
      echo "Error: missing project name. Usage: agentkit new <name> [targetDir] [--profile <p>] [--stage <s>] [--stack <st>] [--no-git] [--force]" >&2
      exit 1
    fi
    shift || true
    TARGET="$(pwd)"
    EXTRA=()
    while [[ $# -gt 0 ]]; do
      case "$1" in
        -p|--profile|--stage|--stack)
          EXTRA+=("$1" "${2:-}")
          shift 2
          ;;
        -f|--force|--no-git|--ui-shell)
          EXTRA+=("$1")
          shift
          ;;
        -*)
          EXTRA+=("$1")
          shift
          ;;
        *)
          TARGET="$1"
          shift
          ;;
      esac
    done
    exec "$SCRIPT_DIR/new-project.sh" --name "$NAME" --target "$TARGET" "${EXTRA[@]}"
    ;;
  install)
    TARGET="${1:-}"
    if [[ -z "$TARGET" ]]; then
      echo "Error: missing target directory. Usage: agentkit install <targetDir> [--force]" >&2
      exit 1
    fi
    shift || true
    exec "$SCRIPT_DIR/install.sh" "$TARGET" "$@"
    ;;
  sync)
    SOURCE="${1:-}"
    if [[ -z "$SOURCE" ]]; then
      echo "Error: missing source path or git URL. Usage: agentkit sync <source> [targetRepo]" >&2
      exit 1
    fi
    TARGET="${2:-$(pwd)}"
    exec "$SCRIPT_DIR/sync-core.sh" "$SOURCE" "$TARGET"
    ;;
  validate)
    TARGET="${1:-$(pwd)}"
    exec "$SCRIPT_DIR/validate.sh" "$TARGET"
    ;;
  version)
    if [[ -f "$CORE_DIR/VERSION" ]]; then
      echo "AgentKit Core $(tr -d '[:space:]' < "$CORE_DIR/VERSION")"
    else
      echo "AgentKit Core (VERSION file not found)"
    fi
    ;;
  help|-h|--help)
    show_usage
    ;;
  *)
    echo "Unknown command '$CMD'. Run 'agentkit help' for usage." >&2
    exit 1
    ;;
esac
