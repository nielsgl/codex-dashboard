#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat >&2 <<USAGE
Usage: scripts/search_messages.sh --query <text> [options]
Options:
  --query <text>              Required search query
  --project <project_id>      Filter by project id
  --project-name <name>       Filter by project name
  --role user|assistant       Filter by role
  --from YYYY-MM-DD           Start date
  --to YYYY-MM-DD             End date
  --include-silent true|false Include silent threads
  --min-score <0..1>          Minimum fuzzy score
  --sort score|timestamp      Sort mode (default: score)
  --limit <n>                 Page size (default: 50)
  --offset <n>                Offset (default: 0)
USAGE
}

QUERY=""
PROJECT=""
PROJECT_NAME=""
ROLE=""
FROM=""
TO=""
INCLUDE_SILENT=""
MIN_SCORE=""
SORT="score"
LIMIT="50"
OFFSET="0"

rawurlencode() {
  local input="${1:-}"
  local output=""
  local i
  local char
  for ((i = 0; i < ${#input}; i++)); do
    char="${input:i:1}"
    case "$char" in
      [a-zA-Z0-9.~_-]) output+="${char}" ;;
      *) printf -v output '%s%%%02X' "$output" "'$char" ;;
    esac
  done
  printf '%s' "$output"
}

append_query() {
  local key="$1"
  local value="$2"
  QUERY_PARTS+=("${key}=$(rawurlencode "$value")")
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --query) QUERY="${2:-}"; shift 2 ;;
    --project) PROJECT="${2:-}"; shift 2 ;;
    --project-name) PROJECT_NAME="${2:-}"; shift 2 ;;
    --role) ROLE="${2:-}"; shift 2 ;;
    --from) FROM="${2:-}"; shift 2 ;;
    --to) TO="${2:-}"; shift 2 ;;
    --include-silent) INCLUDE_SILENT="${2:-}"; shift 2 ;;
    --min-score) MIN_SCORE="${2:-}"; shift 2 ;;
    --sort) SORT="${2:-score}"; shift 2 ;;
    --limit) LIMIT="${2:-50}"; shift 2 ;;
    --offset) OFFSET="${2:-0}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$QUERY" ]]; then
  echo "--query is required" >&2
  usage
  exit 2
fi

if [[ -n "$PROJECT" && -n "$PROJECT_NAME" ]]; then
  echo "Use either --project or --project-name, not both." >&2
  exit 2
fi

QUERY_PARTS=("q=$(rawurlencode "$QUERY")" "sort=${SORT}" "limit=${LIMIT}" "offset=${OFFSET}")
[[ -n "$PROJECT" ]] && append_query "project" "$PROJECT"
[[ -n "$PROJECT_NAME" ]] && append_query "project_name" "$PROJECT_NAME"
[[ -n "$ROLE" ]] && append_query "role" "$ROLE"
[[ -n "$FROM" ]] && append_query "from" "$FROM"
[[ -n "$TO" ]] && append_query "to" "$TO"
[[ -n "$INCLUDE_SILENT" ]] && append_query "include_silent" "$INCLUDE_SILENT"
[[ -n "$MIN_SCORE" ]] && append_query "min_score" "$MIN_SCORE"

QUERY_STRING="$(IFS='&'; echo "${QUERY_PARTS[*]}")"
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
"${DIR}/api_client.sh" GET /search/messages --query "$QUERY_STRING"
