from __future__ import annotations

from pathlib import Path


def normalize_cwd(cwd: str | None) -> str:
    if not cwd:
        return "<unknown>"

    path = Path(cwd)
    parts = path.parts

    # common local pattern: /Users/<user>/code/<project>
    if len(parts) >= 5 and parts[1] == "Users" and parts[3] == "code":
        return f"/Users/<user>/code/{parts[4]}"

    # fallback: mask username only
    if len(parts) >= 3 and parts[1] == "Users":
        return "/Users/<user>" + ("/" + "/".join(parts[3:]) if len(parts) > 3 else "")

    return cwd


def project_name_from_cwd(normalized_cwd: str) -> str:
    if normalized_cwd == "<unknown>":
        return "unknown"
    bits = [b for b in normalized_cwd.split("/") if b]
    return bits[-1] if bits else "unknown"


def project_id_from_cwd(normalized_cwd: str) -> str:
    safe = normalized_cwd.replace("/", "_").replace("<", "").replace(">", "")
    return safe.strip("_") or "unknown"
