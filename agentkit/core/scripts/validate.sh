#!/usr/bin/env bash
# Validate AgentKit repository structure, specs, links, and secret hygiene.
# Usage: ./agentkit/core/scripts/validate.sh [--repo <repo-dir>]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ARG=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    -r|--repo)
      REPO_ARG="${2:-}"
      shift 2
      ;;
    -h|--help)
      echo "Usage: $0 [--repo <repo-dir>]"
      exit 0
      ;;
    -*)
      echo "Unknown option: $1" >&2
      exit 1
      ;;
    *)
      if [[ -z "$REPO_ARG" ]]; then
        REPO_ARG="$1"
      else
        echo "Unexpected argument: $1" >&2
        exit 1
      fi
      shift
      ;;
  esac
done

if [[ -z "$REPO_ARG" ]]; then
  REPO_ROOT="$(cd "${SCRIPT_DIR}/../../.." && pwd)"
else
  REPO_ROOT="$(cd "$REPO_ARG" && pwd)"
fi

ERRORS=()
WARNINGS=()

add_err()  { ERRORS+=("$1"); }
add_warn() { WARNINGS+=("$1"); }

rel_path() {
  local full="$1"
  echo "${full#${REPO_ROOT}/}"
}

get_front_matter_status() {
  local file="$1"
  awk '
    NR == 1 {
      sub(/\r$/, "")
      if ($0 != "---") exit
      in_fm = 1
      next
    }
    in_fm {
      sub(/\r$/, "")
      if ($0 == "---") exit
      if ($0 ~ /^[[:space:]]*status[[:space:]]*:/) {
        val = $0
        sub(/^[[:space:]]*status[[:space:]]*:[[:space:]]*/, "", val)
        if (val ~ /^"[^"]*"/) {
          sub(/^"/, "", val); sub(/".*$/, "", val)
        } else if (val ~ /^'\''[^'\'']*'\''/) {
          sub(/^'\''/, "", val); sub(/'\''.*$/, "", val)
        } else {
          sub(/[[:space:]]+#.*$/, "", val)
        }
        gsub(/^[[:space:]]+|[[:space:]]+$/, "", val)
        print val
        exit
      }
    }
  ' "$file"
}

is_allowed_status() {
  case "$1" in
    "Draft"|"In Review"|"Approved"|"Implementing"|"Verified"|"Closed"|"Not Started") return 0 ;;
    *) return 1 ;;
  esac
}

echo "AgentKit Validate -> ${REPO_ROOT}"

# ---------------------------------------------------------------------------
# 1. Required core and project files
# ---------------------------------------------------------------------------
REQUIRED_FILES=(
  "AGENTS.md"
  "agentkit/INDEX.md"
  "agentkit/core/VERSION"
  "agentkit/project/BASELINE.md"
  "agentkit/project/project.yaml"
)
MISSING_CORE=0
for rel in "${REQUIRED_FILES[@]}"; do
  if [[ ! -f "${REPO_ROOT}/${rel}" ]]; then
    add_err "[Required File] Missing: ${rel}"
    MISSING_CORE=$((MISSING_CORE + 1))
  fi
done
if [[ "$MISSING_CORE" -eq 0 ]]; then
  echo "  [PASS] Required core/project files (${#REQUIRED_FILES[@]} checked)"
else
  echo "  [FAIL] Required core/project files (${MISSING_CORE} missing)"
fi

# ---------------------------------------------------------------------------
# 2. project.yaml configuration, references & rule exception guardrails
# ---------------------------------------------------------------------------
CFG_ERR_START=${#ERRORS[@]}
PROJ_YAML="${REPO_ROOT}/agentkit/project/project.yaml"
VERSION_FILE="${REPO_ROOT}/agentkit/core/VERSION"
CORE_VER=""
if [[ -f "$VERSION_FILE" ]]; then
  CORE_VER="$(head -n 1 "$VERSION_FILE" | tr -d '\r' | xargs)"
fi

if [[ -f "$PROJ_YAML" ]]; then
  while IFS=$'\t' read -r kind msg; do
    [[ -z "$kind" ]] && continue
    if [[ "$kind" == "ERR" ]]; then
      add_err "$msg"
    elif [[ "$kind" == "WARN" ]]; then
      add_warn "$msg"
    elif [[ "$kind" == "CHECK_FILE" ]]; then
      # msg is "label|relpath"
      label="${msg%%|*}"
      relp="${msg#*|}"
      if [[ ! -f "${REPO_ROOT}/agentkit/${relp}" ]]; then
        add_err "[Config Path] ${label} not found: agentkit/${relp}"
      fi
    fi
  done < <(awk -v core_ver="$CORE_VER" '
    function trim(s) { gsub(/^[[:space:]]+|[[:space:]]+$/, "", s); return s }
    function unquote(s) {
      s = trim(s)
      if ((s ~ /^".*"$/) || (s ~ /^'\''.*'\''$/)) {
        s = substr(s, 2, length(s) - 2)
      }
      return trim(s)
    }
    function is_non_neg(id) {
      return (id == "CR-SEC-001" || id == "CR-SEC-002" || id == "CR-SDD-001" || id == "CR-SCOPE-001" || id == "CR-VERIFY-001" || id == "CR-TDD-001" || id == "CR-TDD-002" || id == "CR-GIT-001" || id == "CR-DEP-001")
    }
    function flush_rule() {
      if (pending_id != "" && !pending_reason) {
        print "ERR\t[Config Rules] rules.not_applicable entry '\''" pending_id "'\'' is missing a non-empty '\''reason:'\'' in agentkit/project/project.yaml"
      }
      pending_id = ""; pending_reason = 0
    }
    {
      line = $0
      sub(/\r$/, "", line)
      t = trim(line)
      if (t == "" || t ~ /^#/) next
      sub(/[[:space:]]+#.*$/, "", line)
      ct = trim(line)

      if (line ~ /^[A-Za-z0-9_-]+[[:space:]]*:/) {
        flush_rule()
        key = line; sub(/[[:space:]]*:.*$/, "", key)
        val = line; sub(/^[A-Za-z0-9_-]+[[:space:]]*:[[:space:]]*/, "", val)
        val = unquote(val)
        sec = key; subsec = ""
        if (key == "stage") {
          found_stage = 1
          if (val != "mvp" && val != "production") {
            print "ERR\t[Config] Invalid stage '\''" val "'\'' in agentkit/project/project.yaml (allowed: mvp, production)"
          }
        } else if (key == "profile" && val != "") {
          if (val != "fullstack" && val != "backend-api" && val != "frontend" && val != "ai-service" && val != "cli" && val != "library") {
            print "ERR\t[Config] Invalid profile '\''" val "'\'' in agentkit/project/project.yaml (allowed: fullstack, backend-api, frontend, ai-service, cli, library)"
          }
        } else if (key == "agentkit_version" && core_ver != "" && val != "" && val != core_ver) {
          print "WARN\t[Config Version] project.yaml agentkit_version='\''" val "'\'' differs from agentkit/core/VERSION='\''" core_ver "'\''"
        }
        next
      }

      if (line ~ /^  [A-Za-z0-9_-]+[[:space:]]*:/) {
        flush_rule()
        skey = line; sub(/^  /, "", skey); sub(/[[:space:]]*:.*$/, "", skey)
        sval = line; sub(/^  [A-Za-z0-9_-]+[[:space:]]*:[[:space:]]*/, "", sval)
        sval = unquote(sval)
        subsec = skey
        if (sec == "personas" && skey == "base" && sval != "") {
          print "CHECK_FILE\tpersonas.base|" sval
        }
        next
      }

      if ((sec == "standards" && subsec == "enabled") || (sec == "personas" && subsec == "active")) {
        if (ct ~ /^-[[:space:]]+/) {
          item = ct; sub(/^-[[:space:]]+/, "", item)
          item = unquote(item)
          if (item != "") {
            print "CHECK_FILE\t" sec "." subsec " target|" item
          }
        }
        next
      }

      if (sec == "rules" && subsec == "not_applicable") {
        if (ct ~ /^-[[:space:]]+id[[:space:]]*:/) {
          flush_rule()
          rid = ct; sub(/^-[[:space:]]+id[[:space:]]*:[[:space:]]*/, "", rid)
          pending_id = unquote(rid); pending_reason = 0
          if (is_non_neg(pending_id)) {
            print "ERR\t[Config Rules] Non-negotiable universal rule '\''" pending_id "'\'' cannot be marked not_applicable in agentkit/project/project.yaml"
          }
        } else if (pending_id != "" && ct ~ /^reason[[:space:]]*:/) {
          rval = ct; sub(/^reason[[:space:]]*:[[:space:]]*/, "", rval)
          if (unquote(rval) != "") pending_reason = 1
        }
        next
      }
    }
    END {
      flush_rule()
      if (!found_stage) {
        print "WARN\t[Config] Missing '\''stage:'\'' (mvp | production) in agentkit/project/project.yaml"
      }
    }
  ' "$PROJ_YAML")
fi
CFG_ERR_COUNT=$((${#ERRORS[@]} - CFG_ERR_START))
if [[ "$CFG_ERR_COUNT" -eq 0 ]]; then
  echo "  [PASS] project.yaml config, references & rule guardrails"
else
  echo "  [FAIL] project.yaml config, references & rule guardrails (${CFG_ERR_COUNT} error(s))"
fi

# ---------------------------------------------------------------------------
# 3. Specs: front-matter status, hard gate, required sections
# ---------------------------------------------------------------------------
SPEC_FILES_CHECKED=0
ANY_IMPLEMENTING=0
SPEC_ERR_START=${#ERRORS[@]}
SPECS_ROOT="${REPO_ROOT}/agentkit/project/specifications"

if [[ -d "$SPECS_ROOT" ]]; then
  for dir in "${SPECS_ROOT}"/*/; do
    [[ -d "$dir" ]] || continue
    dir_name="$(basename "${dir%/}")"
    req_status=""
    des_status=""
    tsk_status=""

    for name in requirements.md design.md tasks.md README.md; do
      f="${dir}${name}"
      [[ -f "$f" ]] || continue
      SPEC_FILES_CHECKED=$((SPEC_FILES_CHECKED + 1))
      rel="$(rel_path "$f")"
      status="$(get_front_matter_status "$f")"

      if [[ -z "$status" ]]; then
        add_err "[Spec Status] Missing YAML front-matter 'status:' in ${rel}"
      elif ! is_allowed_status "$status"; then
        add_err "[Spec Status] Invalid status '${status}' in ${rel} (allowed: Draft, In Review, Approved, Implementing, Verified, Closed, Not Started)"
      else
        case "$name" in
          requirements.md) req_status="$status" ;;
          design.md)       des_status="$status" ;;
          tasks.md)        tsk_status="$status" ;;
        esac
      fi

      if [[ "$name" == "requirements.md" ]]; then
        if ! grep -Eiq '^#{1,6}[[:space:]]+.*Acceptance Criteria' "$f"; then
          add_err "[Spec Section] Missing 'Acceptance Criteria' heading in ${rel}"
        fi
      fi
      if [[ "$name" == "design.md" ]]; then
        if ! grep -Eiq '^#{1,6}[[:space:]]+.*(Traceability|Security)' "$f"; then
          add_err "[Spec Section] Missing 'Traceability' or 'Security' heading in ${rel}"
        fi
      fi
    done

    if [[ "$tsk_status" == "Implementing" ]]; then
      ANY_IMPLEMENTING=1
      if [[ "$req_status" != "Approved" || "$des_status" != "Approved" ]]; then
        add_err "[Hard Gate] agentkit/project/specifications/${dir_name}/tasks.md is 'Implementing' but requirements.md='${req_status:-missing}' and design.md='${des_status:-missing}' (both must be 'Approved')"
      fi
    fi
  done
fi
if [[ "$ANY_IMPLEMENTING" -eq 1 && -f "$PROJ_YAML" ]]; then
  if grep -Eq '<(project-name|build command|unit test command)>' "$PROJ_YAML"; then
    add_warn "[Config] agentkit/project/project.yaml still contains starter placeholders while a module is Implementing"
  fi
fi
SPEC_ERR_COUNT=$((${#ERRORS[@]} - SPEC_ERR_START))
if [[ "$SPEC_ERR_COUNT" -eq 0 ]]; then
  echo "  [PASS] Spec front-matter, gates & sections (${SPEC_FILES_CHECKED} files checked)"
else
  echo "  [FAIL] Spec front-matter, gates & sections (${SPEC_ERR_COUNT} error(s))"
fi

# ---------------------------------------------------------------------------
# 3. Relative markdown links under agentkit/
# ---------------------------------------------------------------------------
LINK_ERR_START=${#ERRORS[@]}
LINKS_CHECKED=0
AGENTKIT_DIR="${REPO_ROOT}/agentkit"

if [[ -d "$AGENTKIT_DIR" ]]; then
  while IFS= read -r -d '' md; do
    md_dir="$(dirname "$md")"
    rel_file="$(rel_path "$md")"
    # Strip fenced code blocks and inline code, then extract markdown link targets
    while IFS= read -r target; do
      [[ -z "$target" ]] && continue
      # Remove optional title after whitespace
      if [[ "$target" == \<*\>* ]]; then
        target="${target#<}"
        target="${target%%>*}"
      else
        target="${target%%[[:space:]]*}"
      fi
      # Ignore external / anchor / data URIs
      if [[ "$target" =~ ^([Hh][Tt][Tt][Pp][Ss]?://|[Mm][Aa][Ii][Ll][Tt][Oo]:|[Tt][Ee][Ll]:|[Dd][Aa][Tt][Aa]:|#) ]]; then
        continue
      fi
      # Skip template placeholders containing <, >, or XXXX
      if [[ "$target" == *"<"* || "$target" == *">"* || "$target" == *"XXXX"* ]]; then
        continue
      fi
      # Strip fragment and query
      clean="${target%%#*}"
      clean="${clean%%\?*}"
      [[ -z "$clean" ]] && continue
      # Decode %20
      clean="${clean//%20/ }"

      LINKS_CHECKED=$((LINKS_CHECKED + 1))
      if [[ "$clean" == /* ]]; then
        resolved="${REPO_ROOT}${clean}"
      else
        resolved="${md_dir}/${clean}"
      fi
      if [[ ! -e "$resolved" ]]; then
        add_err "[Broken Link] ${rel_file} -> ${target}"
      fi
    done < <(awk '
      /^```/ { in_code = !in_code; next }
      in_code { next }
      {
        line = $0
        sub(/\r$/, "", line)
        gsub(/`[^`]*`/, "", line)
        while (match(line, /\[[^]]*\]\([^)]+\)/)) {
          seg = substr(line, RSTART, RLENGTH)
          sub(/^\[[^]]*\]\(/, "", seg)
          sub(/\)$/, "", seg)
          print seg
          line = substr(line, RSTART + RLENGTH)
        }
      }
    ' "$md")
  done < <(find "$AGENTKIT_DIR" -type f -name '*.md' -print0)
fi
LINK_ERR_COUNT=$((${#ERRORS[@]} - LINK_ERR_START))
if [[ "$LINK_ERR_COUNT" -eq 0 ]]; then
  echo "  [PASS] Relative markdown links (${LINKS_CHECKED} checked)"
else
  echo "  [FAIL] Relative markdown links (${LINK_ERR_COUNT} broken)"
fi

# ---------------------------------------------------------------------------
# 4. Secret scan across repository
# ---------------------------------------------------------------------------
SECRET_ERR_START=${#ERRORS[@]}
FILES_SCANNED=0

PLACEHOLDER_RE='(example|placeholder|changeme|change[_-]?me|your[_-]|replace|dummy|fake|sample|todo|redacted|xxx+|^\*+$|^\$\{|^<.*>$|^\{\{.*\}\}$|process\.env|System\.getenv|env\[|localhost|not-a-secret|test[_-]?(pass|key|secret|token)|secret[_-]?value|my[_-]?(pass|key|secret|token))'

while IFS= read -r -d '' f; do
  base="$(basename "$f")"
  rel="$(rel_path "$f")"
  [[ "$base" == "validate.ps1" || "$base" == "validate.sh" || "$rel" == "agentkit/core/scripts/validate.ps1" || "$rel" == "agentkit/core/scripts/validate.sh" ]] && continue
  # Skip common binary extensions
  case "${base##*.}" in
    png|jpg|jpeg|gif|ico|pdf|zip|tar|gz|jar|war|class|exe|dll|so|dylib|woff|woff2|ttf|eot|mp4|mp3|bin) continue ;;
  esac

  FILES_SCANNED=$((FILES_SCANNED + 1))

  is_doc=0
  if [[ "$base" == *.md || "$rel" == agentkit/core/scripts/templates/* ]]; then
    is_doc=1
  fi

  # AWS access keys
  while IFS=: read -r ln content; do
    [[ -z "$ln" ]] && continue
    if [[ "$content" != *"AKIAIOSFODNN7EXAMPLE"* ]]; then
      add_err "[Secret] Possible AWS key in ${rel}:${ln}"
    fi
  done < <(grep -En '\b(AKIA|ASIA)[0-9A-Z]{16}\b' "$f" 2>/dev/null || true)

  # Private key headers
  while IFS=: read -r ln content; do
    [[ -z "$ln" ]] && continue
    if [[ "$is_doc" -eq 1 ]] && echo "$content" | grep -Eiq '(example|placeholder|redacted|pattern|regex|detect)'; then
      continue
    fi
    add_err "[Secret] Private key header in ${rel}:${ln}"
  done < <(grep -En '-----BEGIN (RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----' "$f" 2>/dev/null || true)

  # GitHub tokens
  while IFS=: read -r ln _content; do
    [[ -z "$ln" ]] && continue
    add_err "[Secret] Possible GitHub token in ${rel}:${ln}"
  done < <(grep -En '\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36}\b' "$f" 2>/dev/null || true)

  # Generic credential assignments (skip docs/templates to avoid false positives)
  if [[ "$is_doc" -eq 0 ]]; then
    while IFS=: read -r ln content; do
      [[ -z "$ln" ]] && continue
      val="$(echo "$content" | sed -E 's/.*[=:][[:space:]]*["'\'']([^"'\'']+)["'\''].*/\1/')"
      if ! echo "$val" | grep -Eiq "$PLACEHOLDER_RE"; then
        add_err "[Secret] Possible hardcoded secret in ${rel}:${ln}"
      fi
    done < <(grep -Ein '\b(api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token|password|passwd)[[:space:]]*[:=][[:space:]]*["'\''][^"'\'']{8,}["'\'']' "$f" 2>/dev/null || true)
  fi
done < <(find "$REPO_ROOT" \
  \( -name .git -o -name node_modules -o -name target -o -name .agentkit-backup -o -name .scratch-install -o -name .scratch-test -o -name dist -o -name build -o -name bin -o -name obj \) -prune \
  -o -type f -print0)

SECRET_ERR_COUNT=$((${#ERRORS[@]} - SECRET_ERR_START))
if [[ "$SECRET_ERR_COUNT" -eq 0 ]]; then
  echo "  [PASS] Secret scan (${FILES_SCANNED} files scanned)"
else
  echo "  [FAIL] Secret scan (${SECRET_ERR_COUNT} finding(s))"
fi

# ---------------------------------------------------------------------------
# 6. Optional Dashboard Shell config (agentkit/project/config/ui-shell.json)
# ---------------------------------------------------------------------------
UI_SHELL_FILE="${REPO_ROOT}/agentkit/project/config/ui-shell.json"
if [[ -f "$UI_SHELL_FILE" ]]; then
  UI_ERR_START=${#ERRORS[@]}
  if command -v python3 >/dev/null 2>&1 || command -v python >/dev/null 2>&1; then
    PY_BIN="$(command -v python3 || command -v python)"
    while IFS= read -r line; do
      [[ -n "$line" ]] && add_err "$line"
    done < <("$PY_BIN" - "$UI_SHELL_FILE" <<'PYEOF'
import json, sys
p = sys.argv[1]
try:
    with open(p, 'r', encoding='utf-8') as f:
        cfg = json.load(f)
except Exception as e:
    print(f"[UI Shell] agentkit/project/config/ui-shell.json -> invalid JSON: {e}")
    sys.exit(0)
if not isinstance(cfg.get("enabled"), bool):
    print("[UI Shell] agentkit/project/config/ui-shell.json -> 'enabled' must be a boolean")
seen = set()
def walk(items):
    for item in items or []:
        if not isinstance(item, dict):
            continue
        rf = item.get("requiredFeature")
        if rf is not None and (not isinstance(rf, str) or not rf.strip()):
            print(f"[UI Shell] agentkit/project/config/ui-shell.json -> menu item '{item.get('id')}' has non-string or empty requiredFeature")
        rt = item.get("route")
        if rt is not None:
            if rt in seen:
                print(f"[UI Shell] agentkit/project/config/ui-shell.json -> duplicate menu route '{rt}'")
            seen.add(rt)
        walk(item.get("children"))
walk(cfg.get("menu"))
PYEOF
    )
  fi
  UI_ERR_COUNT=$((${#ERRORS[@]} - UI_ERR_START))
  if [[ "$UI_ERR_COUNT" -eq 0 ]]; then
    echo "  [PASS] Dashboard Shell config (agentkit/project/config/ui-shell.json)"
  else
    echo "  [FAIL] Dashboard Shell config (${UI_ERR_COUNT} error(s))"
  fi
fi

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
echo ""
if [[ "${#WARNINGS[@]}" -gt 0 ]]; then
  echo "Warnings (${#WARNINGS[@]}):"
  for w in "${WARNINGS[@]}"; do echo "  ! $w"; done
fi
if [[ "${#ERRORS[@]}" -gt 0 ]]; then
  echo "Errors (${#ERRORS[@]}):"
  for e in "${ERRORS[@]}"; do echo "  x $e"; done
  echo ""
  echo "Validation FAILED with ${#ERRORS[@]} error(s)."
  exit 1
else
  echo "Validation PASSED (0 errors, ${#WARNINGS[@]} warning(s))."
  exit 0
fi
