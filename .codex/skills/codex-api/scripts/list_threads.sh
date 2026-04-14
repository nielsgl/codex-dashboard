#!/usr/bin/env bash
set -euo pipefail

LIMIT="20"
OFFSET="0"
SORT="updated"
DIRECTION="desc"
PROJECT=""
FROM=""
TO=""
INCLUDE_SILENT=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --limit) LIMIT="${2:-20}"; shift 2 ;;
    --offset) OFFSET="${2:-0}"; shift 2 ;;
    --sort) SORT="${2:-updated}"; shift 2 ;;
    --direction) DIRECTION="${2:-desc}"; shift 2 ;;
    --project) PROJECT="${2:-}"; shift 2 ;;
    --from) FROM="${2:-}"; shift 2 ;;
    --to) TO="${2:-}"; shift 2 ;;
    --include-silent) INCLUDE_SILENT="${2:-}"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

QUERY_PARTS=("limit=${LIMIT}" "offset=${OFFSET}" "sort=${SORT}" "direction=${DIRECTION}")
[[ -n "$PROJECT" ]] && QUERY_PARTS+=("project=${PROJECT}")
[[ -n "$FROM" ]] && QUERY_PARTS+=("from=${FROM}")
[[ -n "$TO" ]] && QUERY_PARTS+=("to=${TO}")
[[ -n "$INCLUDE_SILENT" ]] && QUERY_PARTS+=("include_silent=${INCLUDE_SILENT}")
QUERY="$(IFS='&'; echo "${QUERY_PARTS[*]}")"

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
"${DIR}/api_client.sh" GET /threads --query "$QUERY"
