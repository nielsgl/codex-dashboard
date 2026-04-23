from __future__ import annotations

import json
import hashlib
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Iterable, List

from ..config import settings
from ..services.normalize import (
    normalize_cwd,
    project_id_from_cwd,
    project_name_from_cwd,
)

# Repository policy requires redaction-safe transcript output.
@dataclass
class ThreadRow:
    thread_id: str
    project_id: str
    project_name: str
    cwd_normalized: str
    title_redacted: str
    source: str | None
    model_provider: str | None
    model: str | None
    reasoning_effort: str | None
    created_at: datetime
    updated_at: datetime
    archived: bool
    cli_version: str | None
    tokens_used: float


@dataclass
class ThreadMessageRow:
    message_id: str
    thread_id: str
    project_id: str
    project_name: str
    session_directory: str
    message_timestamp: datetime
    role: str
    text_unredacted: str
    text_normalized: str
    text_stemmed: str


def _epoch_to_dt(epoch: int | None) -> datetime:
    if epoch is None:
        return datetime.fromtimestamp(0, tz=timezone.utc)
    return datetime.fromtimestamp(epoch, tz=timezone.utc)


def _parse_dt(value: object) -> datetime:
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(int(value), tz=timezone.utc)
    if isinstance(value, str):
        iso = value.strip()
        if not iso:
            return datetime.fromtimestamp(0, tz=timezone.utc)
        if iso.endswith("Z"):
            iso = iso[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(iso)
        except ValueError:
            return datetime.fromtimestamp(0, tz=timezone.utc)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    return datetime.fromtimestamp(0, tz=timezone.utc)


def _read_state_threads(path: Path) -> List[ThreadRow]:
    con = sqlite3.connect(str(path))
    con.row_factory = sqlite3.Row
    rows = con.execute(
        """
        SELECT id, cwd, title, source, model_provider, model, reasoning_effort,
               created_at, updated_at, archived, cli_version, tokens_used
        FROM threads
        """
    ).fetchall()
    con.close()

    result: List[ThreadRow] = []
    for row in rows:
        normalized = normalize_cwd(row["cwd"])
        result.append(
            ThreadRow(
                thread_id=row["id"],
                project_id=project_id_from_cwd(normalized),
                project_name=project_name_from_cwd(normalized),
                cwd_normalized=normalized,
                title_redacted=(row["title"] or "")[:80],
                source=row["source"],
                model_provider=row["model_provider"],
                model=row["model"],
                reasoning_effort=row["reasoning_effort"],
                created_at=_epoch_to_dt(row["created_at"]),
                updated_at=_epoch_to_dt(row["updated_at"]),
                archived=bool(row["archived"]),
                cli_version=row["cli_version"],
                tokens_used=float(row["tokens_used"] or 0),
            )
        )
    return result


def _session_day(path: Path, sessions_root: Path) -> datetime.date | None:
    try:
        rel = path.relative_to(sessions_root)
    except ValueError:
        return None

    if len(rel.parts) < 4:
        return None

    try:
        year = int(rel.parts[0])
        month = int(rel.parts[1])
        day = int(rel.parts[2])
        return datetime(year, month, day, tzinfo=timezone.utc).date()
    except ValueError:
        return None


def _read_session_rollout_threads(
    codex_home: Path, known_thread_ids: Iterable[str], max_age_days: int = 7
) -> List[ThreadRow]:
    sessions_root = codex_home / "sessions"
    if not sessions_root.exists():
        return []

    known = set(known_thread_ids)
    seen: set[str] = set()
    cutoff = datetime.now(timezone.utc).date() - timedelta(days=max_age_days)
    threads: List[ThreadRow] = []

    for rollout_path in sorted(sessions_root.rglob("*.jsonl"), reverse=True):
        day = _session_day(rollout_path, sessions_root)
        if day and day < cutoff:
            continue

        try:
            with rollout_path.open("r", encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    if obj.get("type") != "session_meta":
                        continue

                    payload = (
                        obj.get("payload")
                        if isinstance(obj.get("payload"), dict)
                        else {}
                    )
                    thread_id = payload.get("id")
                    if not isinstance(thread_id, str):
                        continue
                    if thread_id in known or thread_id in seen:
                        continue

                    created = _parse_dt(
                        payload.get("timestamp") or obj.get("timestamp")
                    )
                    cwd_raw = (
                        payload.get("cwd")
                        if isinstance(payload.get("cwd"), str)
                        else None
                    )
                    normalized = normalize_cwd(cwd_raw)
                    title = (
                        payload.get("thread_name")
                        if isinstance(payload.get("thread_name"), str)
                        else ""
                    )

                    threads.append(
                        ThreadRow(
                            thread_id=thread_id,
                            project_id=project_id_from_cwd(normalized),
                            project_name=project_name_from_cwd(normalized),
                            cwd_normalized=normalized,
                            title_redacted=title[:80],
                            source=(
                                payload.get("source")
                                if isinstance(payload.get("source"), str)
                                else None
                            ),
                            model_provider=(
                                payload.get("model_provider")
                                if isinstance(payload.get("model_provider"), str)
                                else None
                            ),
                            model=None,
                            reasoning_effort=None,
                            created_at=created,
                            updated_at=created,
                            archived=False,
                            cli_version=(
                                payload.get("cli_version")
                                if isinstance(payload.get("cli_version"), str)
                                else None
                            ),
                            tokens_used=0,
                        )
                    )
                    seen.add(thread_id)
        except OSError:
            continue

    return threads


def _read_logs_daily(path: Path) -> Dict[tuple[str, str], dict]:
    if not path.exists():
        return {}

    con = sqlite3.connect(str(path))
    con.row_factory = sqlite3.Row
    table_exists = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='logs' LIMIT 1"
    ).fetchone()
    if not table_exists:
        con.close()
        return {}

    columns = {row[1] for row in con.execute("PRAGMA table_info(logs)").fetchall()}
    required = {"ts", "thread_id", "level"}
    if not required.issubset(columns):
        con.close()
        return {}

    rows = con.execute(
        """
        SELECT date(ts, 'unixepoch') AS d,
               thread_id,
               count(*) AS message_events,
               sum(CASE WHEN level='ERROR' THEN 1 ELSE 0 END) AS error_events,
               sum(CASE WHEN level='WARN' THEN 1 ELSE 0 END) AS warn_events
        FROM logs
        WHERE thread_id IS NOT NULL
        GROUP BY d, thread_id
        """
    ).fetchall()
    con.close()

    out: Dict[tuple[str, str], dict] = {}
    for row in rows:
        out[(row["d"], row["thread_id"])] = {
            "message_events": int(row["message_events"] or 0),
            "error_events": int(row["error_events"] or 0),
            "warn_events": int(row["warn_events"] or 0),
        }
    return out


def _has_logs_source(path: Path) -> bool:
    if not path.exists():
        return False

    con = sqlite3.connect(str(path))
    con.row_factory = sqlite3.Row
    table_exists = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='logs' LIMIT 1"
    ).fetchone()
    if not table_exists:
        con.close()
        return False

    columns = {row[1] for row in con.execute("PRAGMA table_info(logs)").fetchall()}
    con.close()

    required = {"ts", "thread_id", "level"}
    return required.issubset(columns)


def _read_history_daily(path: Path) -> Dict[str, int]:
    if not path.exists():
        return {}

    counts: Dict[str, int] = {}
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            ts = obj.get("ts")
            if ts is None:
                continue
            day = datetime.fromtimestamp(int(ts), tz=timezone.utc).date().isoformat()
            counts[day] = counts.get(day, 0) + len(obj.get("text", ""))
    return counts


def read_rollout_chat_turns_daily(
    codex_home: Path,
    thread_ids: Iterable[str] | None = None,
    max_age_days: int = 3650,
) -> Dict[tuple[str, str], int]:
    sessions_root = codex_home / "sessions"
    if not sessions_root.exists():
        return {}

    thread_filter = set(thread_ids) if thread_ids is not None else None
    cutoff = datetime.now(timezone.utc).date() - timedelta(days=max_age_days)
    counts: Dict[tuple[str, str], int] = {}

    for rollout_path in sorted(sessions_root.rglob("*.jsonl"), reverse=True):
        day = _session_day(rollout_path, sessions_root)
        if day and day < cutoff:
            continue

        file_thread_id = _thread_id_from_rollout_path(rollout_path)
        try:
            with rollout_path.open("r", encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    if obj.get("type") == "session_meta":
                        payload = (
                            obj.get("payload")
                            if isinstance(obj.get("payload"), dict)
                            else None
                        )
                        candidate = payload.get("id") if payload else None
                        if isinstance(candidate, str):
                            file_thread_id = candidate
                        continue

                    if obj.get("type") != "response_item":
                        continue

                    payload = (
                        obj.get("payload")
                        if isinstance(obj.get("payload"), dict)
                        else None
                    )
                    if not payload or payload.get("type") != "message":
                        continue

                    role = payload.get("role")
                    if role not in {"user", "assistant"}:
                        continue

                    if not file_thread_id:
                        continue
                    if (
                        thread_filter is not None
                        and file_thread_id not in thread_filter
                    ):
                        continue

                    ts = _parse_dt(obj.get("timestamp"))
                    date_key = ts.date().isoformat()
                    key = (date_key, file_thread_id)
                    counts[key] = counts.get(key, 0) + 1
        except OSError:
            continue

    return counts


def read_thread_chat_turn_breakdown(
    codex_home: Path,
    thread_id: str,
    max_age_days: int = 3650,
) -> dict[str, object] | None:
    sessions_root = codex_home / "sessions"
    if not sessions_root.exists() or not thread_id:
        return None

    cutoff = datetime.now(timezone.utc).date() - timedelta(days=max_age_days)
    per_day: dict[str, dict[str, int]] = {}
    user_messages = 0
    assistant_messages = 0
    unique_turn_ids: set[str] = set()

    for rollout_path in sorted(sessions_root.rglob("*.jsonl"), reverse=True):
        day = _session_day(rollout_path, sessions_root)
        if day and day < cutoff:
            continue

        file_thread_id = _thread_id_from_rollout_path(rollout_path)

        try:
            with rollout_path.open("r", encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    if obj.get("type") == "session_meta":
                        payload = (
                            obj.get("payload")
                            if isinstance(obj.get("payload"), dict)
                            else None
                        )
                        candidate = payload.get("id") if payload else None
                        if isinstance(candidate, str):
                            file_thread_id = candidate
                        continue

                    if file_thread_id != thread_id:
                        continue

                    turn_context = (
                        obj.get("turn_context")
                        if isinstance(obj.get("turn_context"), dict)
                        else None
                    )
                    turn_id = turn_context.get("turn_id") if turn_context else None
                    if isinstance(turn_id, str) and turn_id:
                        unique_turn_ids.add(turn_id)

                    if obj.get("type") != "response_item":
                        continue

                    payload = (
                        obj.get("payload")
                        if isinstance(obj.get("payload"), dict)
                        else None
                    )
                    if not payload or payload.get("type") != "message":
                        continue

                    role = payload.get("role")
                    if role not in {"user", "assistant"}:
                        continue

                    ts = _parse_dt(obj.get("timestamp"))
                    date_key = ts.date().isoformat()
                    day_bucket = per_day.setdefault(
                        date_key,
                        {
                            "user_messages": 0,
                            "assistant_messages": 0,
                            "total_messages": 0,
                        },
                    )

                    day_bucket["total_messages"] += 1
                    if role == "user":
                        day_bucket["user_messages"] += 1
                        user_messages += 1
                    else:
                        day_bucket["assistant_messages"] += 1
                        assistant_messages += 1
        except OSError:
            continue

    total_messages = user_messages + assistant_messages
    if total_messages == 0 and not unique_turn_ids:
        return None

    return {
        "user_messages": user_messages,
        "assistant_messages": assistant_messages,
        "total_messages": total_messages,
        "turn_context_count": len(unique_turn_ids),
        "unique_turn_id_count": len(unique_turn_ids),
        "daily": [
            {
                "date": day,
                "user_messages": counts["user_messages"],
                "assistant_messages": counts["assistant_messages"],
                "total_messages": counts["total_messages"],
            }
            for day, counts in sorted(per_day.items())
        ],
    }


def _collect_text_fragments(value: object, out: list[str], depth: int = 0) -> None:
    if depth > 3:
        return

    if isinstance(value, str):
        text = value.strip()
        if text:
            out.append(text)
        return

    if isinstance(value, list):
        for item in value:
            _collect_text_fragments(item, out, depth + 1)
        return

    if isinstance(value, dict):
        for key in ("text", "value", "content", "input_text", "output_text"):
            if key in value:
                _collect_text_fragments(value.get(key), out, depth + 1)


def _redact_message_text(text: str) -> str:
    redacted = text
    lowered = redacted.lower()
    sensitive_markers = (
        "<instructions>",
        "<environment_context>",
        "execution policy:",
        "# agents.md",
        "<turn_aborted>",
    )
    if any(marker in lowered for marker in sensitive_markers):
        return "[REDACTED_SENSITIVE_CONTENT]"

    redacted = re.sub(
        r"\b[\w._%+-]+@[\w.-]+\.[A-Za-z]{2,}\b", "[REDACTED_EMAIL]", redacted
    )
    redacted = re.sub(r"\b(sk|rk|pk)-[A-Za-z0-9_-]{8,}\b", "[REDACTED_TOKEN]", redacted)
    redacted = re.sub(
        r"\bBearer\s+[A-Za-z0-9._~-]+\b",
        "Bearer [REDACTED_TOKEN]",
        redacted,
        flags=re.IGNORECASE,
    )
    redacted = re.sub(r"/Users/[\w.\-/]+", "/Users/[REDACTED_PATH]", redacted)
    redacted = re.sub(r"~/(?:[\w.-]+/)*[\w.-]+", "~/[REDACTED_PATH]", redacted)
    redacted = re.sub(r"```[\s\S]*?```", "[REDACTED_BLOCK]", redacted)
    redacted = re.sub(r"<[^>]+>", "", redacted)
    redacted = re.sub(r"\s+", " ", redacted).strip()

    if len(redacted) > 280:
        redacted = redacted[:280].rstrip() + " ...[truncated]"

    if not redacted:
        return "[REDACTED_EMPTY]"

    return redacted


def _extract_message_text(payload: dict) -> str:
    fragments: list[str] = []
    _collect_text_fragments(payload.get("content"), fragments)
    _collect_text_fragments(payload.get("text"), fragments)
    _collect_text_fragments(payload.get("message"), fragments)

    merged = "\n".join(fragment for fragment in fragments if fragment)
    if not merged:
        return ""
    return merged


TOKEN_RE = re.compile(r"[a-z0-9]+")


def normalize_search_text(text: str) -> str:
    lowered = text.lower()
    normalized = re.sub(r"[^a-z0-9]+", " ", lowered)
    return re.sub(r"\s+", " ", normalized).strip()


def stem_token(token: str) -> str:
    value = token.lower()
    if len(value) <= 3:
        return value
    if value.endswith("ies") and len(value) > 4:
        return value[:-3] + "y"
    for suffix in ("ing", "edly", "ed", "es", "s"):
        if value.endswith(suffix) and len(value) > len(suffix) + 2:
            value = value[: -len(suffix)]
            break
    return value


def stem_search_text(text: str) -> str:
    return " ".join(stem_token(token) for token in TOKEN_RE.findall(normalize_search_text(text)))


def _message_id(thread_id: str, ts: datetime, role: str, text: str) -> str:
    digest = hashlib.sha256(
        f"{thread_id}|{ts.isoformat()}|{role}|{text}".encode("utf-8")
    ).hexdigest()
    return digest[:32]


def read_rollout_messages(
    codex_home: Path,
    threads: Iterable[ThreadRow],
    max_age_days: int = 3650,
) -> list[ThreadMessageRow]:
    sessions_root = codex_home / "sessions"
    if not sessions_root.exists():
        return []

    thread_map = {thread.thread_id: thread for thread in threads}
    cutoff = datetime.now(timezone.utc).date() - timedelta(days=max_age_days)
    rows: list[ThreadMessageRow] = []

    for rollout_path in sorted(sessions_root.rglob("*.jsonl"), reverse=True):
        day = _session_day(rollout_path, sessions_root)
        if day and day < cutoff:
            continue

        file_thread_id = _thread_id_from_rollout_path(rollout_path)
        file_session_directory = ""

        try:
            with rollout_path.open("r", encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    if obj.get("type") == "session_meta":
                        payload = (
                            obj.get("payload")
                            if isinstance(obj.get("payload"), dict)
                            else None
                        )
                        candidate = payload.get("id") if payload else None
                        if isinstance(candidate, str):
                            file_thread_id = candidate
                        cwd_candidate = payload.get("cwd") if payload else None
                        if isinstance(cwd_candidate, str) and cwd_candidate.strip():
                            file_session_directory = cwd_candidate.strip()
                        continue

                    if obj.get("type") != "response_item":
                        continue
                    if not file_thread_id:
                        continue

                    payload = (
                        obj.get("payload")
                        if isinstance(obj.get("payload"), dict)
                        else None
                    )
                    if not payload or payload.get("type") != "message":
                        continue

                    role = payload.get("role")
                    if role not in {"user", "assistant"}:
                        continue

                    text_unredacted = _extract_message_text(payload)
                    if not text_unredacted:
                        continue

                    ts = _parse_dt(obj.get("timestamp"))
                    thread_meta = thread_map.get(file_thread_id)

                    session_directory = file_session_directory or (
                        thread_meta.cwd_normalized if thread_meta else "<unknown>"
                    )
                    if thread_meta:
                        project_id = thread_meta.project_id
                        project_name = thread_meta.project_name
                    else:
                        normalized = normalize_cwd(session_directory)
                        project_id = project_id_from_cwd(normalized)
                        project_name = project_name_from_cwd(normalized)

                    rows.append(
                        ThreadMessageRow(
                            message_id=_message_id(file_thread_id, ts, role, text_unredacted),
                            thread_id=file_thread_id,
                            project_id=project_id,
                            project_name=project_name,
                            session_directory=session_directory,
                            message_timestamp=ts,
                            role=role,
                            text_unredacted=text_unredacted,
                            text_normalized=normalize_search_text(text_unredacted),
                            text_stemmed=stem_search_text(text_unredacted),
                        )
                    )
        except OSError:
            continue

    return rows


def read_thread_transcript_redacted(
    codex_home: Path,
    thread_id: str,
    include_unredacted: bool = False,
    max_age_days: int = 3650,
    max_messages: int = 500,
) -> dict[str, object] | None:
    sessions_root = codex_home / "sessions"
    if not sessions_root.exists() or not thread_id:
        return None

    cutoff = datetime.now(timezone.utc).date() - timedelta(days=max_age_days)
    items: list[dict[str, str]] = []

    for rollout_path in sorted(sessions_root.rglob("*.jsonl"), reverse=True):
        day = _session_day(rollout_path, sessions_root)
        if day and day < cutoff:
            continue

        file_thread_id = _thread_id_from_rollout_path(rollout_path)

        try:
            with rollout_path.open("r", encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    if obj.get("type") == "session_meta":
                        payload = (
                            obj.get("payload")
                            if isinstance(obj.get("payload"), dict)
                            else None
                        )
                        candidate = payload.get("id") if payload else None
                        if isinstance(candidate, str):
                            file_thread_id = candidate
                        continue

                    if file_thread_id != thread_id:
                        continue

                    if obj.get("type") != "response_item":
                        continue

                    payload = (
                        obj.get("payload")
                        if isinstance(obj.get("payload"), dict)
                        else None
                    )
                    if not payload or payload.get("type") != "message":
                        continue

                    role = payload.get("role")
                    if role not in {"user", "assistant"}:
                        continue

                    text_unredacted = _extract_message_text(payload)
                    if not text_unredacted:
                        continue

                    text_redacted = _redact_message_text(text_unredacted)

                    ts = _parse_dt(obj.get("timestamp"))
                    item: dict[str, str] = {
                        "timestamp": ts.isoformat().replace("+00:00", "Z"),
                        "role": role,
                        "text_redacted": text_redacted,
                    }
                    if include_unredacted:
                        item["text_unredacted"] = text_unredacted
                    items.append(item)
        except OSError:
            continue

    if not items:
        return None

    items.sort(key=lambda item: item["timestamp"])
    if max_messages > 0 and len(items) > max_messages:
        items = items[-max_messages:]

    return {
        "total_messages": len(items),
        "items": items,
    }


def read_latest_session_cwd_map(
    codex_home: Path,
    thread_ids: Iterable[str] | None = None,
    max_age_days: int = 3650,
) -> dict[str, str]:
    sessions_root = codex_home / "sessions"
    if not sessions_root.exists():
        return {}

    thread_filter = set(thread_ids) if thread_ids is not None else None
    cutoff = datetime.now(timezone.utc).date() - timedelta(days=max_age_days)
    latest_by_thread: dict[str, tuple[datetime, str]] = {}

    for rollout_path in sorted(sessions_root.rglob("*.jsonl"), reverse=True):
        day = _session_day(rollout_path, sessions_root)
        if day and day < cutoff:
            continue

        file_thread_id = _thread_id_from_rollout_path(rollout_path)

        try:
            with rollout_path.open("r", encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    if obj.get("type") != "session_meta":
                        continue

                    payload = obj.get("payload") if isinstance(obj.get("payload"), dict) else None
                    candidate = payload.get("id") if payload else None
                    if isinstance(candidate, str):
                        file_thread_id = candidate

                    if not file_thread_id:
                        continue
                    if thread_filter is not None and file_thread_id not in thread_filter:
                        continue

                    cwd_raw = payload.get("cwd") if payload and isinstance(payload.get("cwd"), str) else None
                    if not cwd_raw:
                        continue

                    ts = _parse_dt(obj.get("timestamp"))
                    previous = latest_by_thread.get(file_thread_id)
                    if previous is None or ts >= previous[0]:
                        latest_by_thread[file_thread_id] = (ts, cwd_raw)
        except OSError:
            continue

    return {thread_id: value[1] for thread_id, value in latest_by_thread.items()}


def _to_int(value: object, default: int = 0) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _normalize_token_usage(payload: object) -> dict[str, int] | None:
    if not isinstance(payload, dict):
        return None

    input_tokens = _to_int(payload.get("input_tokens"))
    cached_input_tokens = _to_int(payload.get("cached_input_tokens"))
    output_tokens = _to_int(payload.get("output_tokens"))
    reasoning_output_tokens = _to_int(payload.get("reasoning_output_tokens"))
    total_tokens = _to_int(payload.get("total_tokens"), input_tokens + output_tokens)

    return {
        "total_tokens": total_tokens,
        "input_tokens": input_tokens,
        "cached_input_tokens": cached_input_tokens,
        "output_tokens": output_tokens,
        "reasoning_output_tokens": reasoning_output_tokens,
    }


THREAD_ID_RE = re.compile(
    r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", re.IGNORECASE
)


def _thread_id_from_rollout_path(path: Path) -> str | None:
    matches = THREAD_ID_RE.findall(path.name)
    if not matches:
        return None
    return matches[-1]


def read_rollout_token_usage_map(
    codex_home: Path,
    thread_ids: Iterable[str] | None = None,
    max_age_days: int = 30,
) -> dict[str, dict[str, int]]:
    sessions_root = codex_home / "sessions"
    if not sessions_root.exists():
        return {}

    thread_filter = set(thread_ids) if thread_ids is not None else None
    if thread_filter is not None and not thread_filter:
        return {}

    cutoff = datetime.now(timezone.utc).date() - timedelta(days=max_age_days)
    usage_by_thread: dict[str, dict[str, int]] = {}

    for rollout_path in sorted(sessions_root.rglob("*.jsonl"), reverse=True):
        day = _session_day(rollout_path, sessions_root)
        if day and day < cutoff:
            continue

        file_thread_id = _thread_id_from_rollout_path(rollout_path)
        file_latest_usage: dict[str, int] | None = None

        try:
            with rollout_path.open("r", encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    if obj.get("type") == "session_meta":
                        payload = (
                            obj.get("payload")
                            if isinstance(obj.get("payload"), dict)
                            else None
                        )
                        candidate = payload.get("id") if payload else None
                        if isinstance(candidate, str):
                            file_thread_id = candidate
                        continue

                    if obj.get("type") != "event_msg":
                        continue

                    event_payload = (
                        obj.get("payload")
                        if isinstance(obj.get("payload"), dict)
                        else None
                    )
                    if not event_payload or event_payload.get("type") != "token_count":
                        continue

                    info = (
                        event_payload.get("info")
                        if isinstance(event_payload.get("info"), dict)
                        else None
                    )
                    if not info:
                        continue

                    usage_payload = info.get("total_token_usage") or info.get(
                        "last_token_usage"
                    )
                    parsed = _normalize_token_usage(usage_payload)
                    if parsed is not None:
                        file_latest_usage = parsed
        except OSError:
            continue

        if not file_thread_id or not file_latest_usage:
            continue

        if thread_filter is not None and file_thread_id not in thread_filter:
            continue

        if file_thread_id not in usage_by_thread:
            usage_by_thread[file_thread_id] = file_latest_usage

        if thread_filter is not None and len(usage_by_thread) >= len(thread_filter):
            break

    return usage_by_thread


def read_rollout_token_usage_daily(
    codex_home: Path,
    thread_ids: Iterable[str] | None = None,
    max_age_days: int = 3650,
) -> dict[tuple[str, str], dict[str, int]]:
    sessions_root = codex_home / "sessions"
    if not sessions_root.exists():
        return {}

    thread_filter = set(thread_ids) if thread_ids is not None else None
    if thread_filter is not None and not thread_filter:
        return {}

    cutoff = datetime.now(timezone.utc).date() - timedelta(days=max_age_days)
    events_by_thread: dict[str, list[tuple[datetime, dict[str, int]]]] = {}

    for rollout_path in sorted(sessions_root.rglob("*.jsonl"), reverse=True):
        day = _session_day(rollout_path, sessions_root)
        if day and day < cutoff:
            continue

        file_thread_id = _thread_id_from_rollout_path(rollout_path)

        try:
            with rollout_path.open("r", encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    if obj.get("type") == "session_meta":
                        payload = (
                            obj.get("payload")
                            if isinstance(obj.get("payload"), dict)
                            else None
                        )
                        candidate = payload.get("id") if payload else None
                        if isinstance(candidate, str):
                            file_thread_id = candidate
                        continue

                    if obj.get("type") != "event_msg":
                        continue

                    event_payload = (
                        obj.get("payload")
                        if isinstance(obj.get("payload"), dict)
                        else None
                    )
                    if not event_payload or event_payload.get("type") != "token_count":
                        continue

                    info = (
                        event_payload.get("info")
                        if isinstance(event_payload.get("info"), dict)
                        else None
                    )
                    if not info:
                        continue

                    usage_payload = info.get("total_token_usage") or info.get(
                        "last_token_usage"
                    )
                    parsed = _normalize_token_usage(usage_payload)
                    if parsed is None:
                        continue

                    if not file_thread_id:
                        continue
                    if (
                        thread_filter is not None
                        and file_thread_id not in thread_filter
                    ):
                        continue

                    ts = _parse_dt(obj.get("timestamp"))
                    events_by_thread.setdefault(file_thread_id, []).append((ts, parsed))
        except OSError:
            continue

    usage_daily: dict[tuple[str, str], dict[str, int]] = {}
    for thread_id, events in events_by_thread.items():
        events.sort(key=lambda item: item[0])
        previous: dict[str, int] | None = None

        for ts, usage in events:
            date_key = ts.date().isoformat()
            key = (date_key, thread_id)
            bucket = usage_daily.setdefault(
                key,
                {
                    "total_tokens": 0,
                    "input_tokens": 0,
                    "cached_input_tokens": 0,
                    "output_tokens": 0,
                    "reasoning_output_tokens": 0,
                },
            )

            if previous is None or usage["total_tokens"] < previous["total_tokens"]:
                delta = usage
            else:
                delta = {
                    "total_tokens": max(
                        usage["total_tokens"] - previous["total_tokens"], 0
                    ),
                    "input_tokens": max(
                        usage["input_tokens"] - previous["input_tokens"], 0
                    ),
                    "cached_input_tokens": max(
                        usage["cached_input_tokens"] - previous["cached_input_tokens"],
                        0,
                    ),
                    "output_tokens": max(
                        usage["output_tokens"] - previous["output_tokens"], 0
                    ),
                    "reasoning_output_tokens": max(
                        usage["reasoning_output_tokens"]
                        - previous["reasoning_output_tokens"],
                        0,
                    ),
                }

            for field in bucket:
                bucket[field] += delta[field]

            previous = usage

    return usage_daily


def read_thread_token_usage_from_rollout(
    codex_home: Path, thread_id: str
) -> dict[str, int] | None:
    if not thread_id:
        return None
    return read_rollout_token_usage_map(codex_home, [thread_id]).get(thread_id)


def load_local_snapshot() -> dict:
    codex_home = settings.codex_home
    state_db = codex_home / "state_5.sqlite"
    logs_db = codex_home / "logs_1.sqlite"

    threads = _read_state_threads(state_db)
    fallback_threads = _read_session_rollout_threads(
        codex_home, {thread.thread_id for thread in threads}
    )
    threads.extend(fallback_threads)
    thread_ids = {thread.thread_id for thread in threads}
    token_usage_by_thread = read_rollout_token_usage_map(
        codex_home, {thread.thread_id for thread in threads}
    )
    token_usage_daily_by_thread = read_rollout_token_usage_daily(
        codex_home, thread_ids=thread_ids
    )
    messages = read_rollout_messages(codex_home, threads)
    chat_turns_daily = read_rollout_chat_turns_daily(codex_home, thread_ids)
    log_daily = _read_logs_daily(logs_db)
    has_logs_source = _has_logs_source(logs_db)
    prompt_chars_daily = _read_history_daily(codex_home / "history.jsonl")

    return {
        "threads": threads,
        "token_usage_by_thread": token_usage_by_thread,
        "token_usage_daily_by_thread": token_usage_daily_by_thread,
        "chat_turns_daily": chat_turns_daily,
        "messages": messages,
        "log_daily": log_daily,
        "has_logs_source": has_logs_source,
        "prompt_chars_daily": prompt_chars_daily,
    }
