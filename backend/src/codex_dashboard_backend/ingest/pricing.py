from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Iterable, List

import httpx
from bs4 import BeautifulSoup

from ..config import settings


@dataclass
class ModelPrice:
    model: str
    input_per_1m: float | None
    cached_input_per_1m: float | None
    output_per_1m: float | None
    notes: str = ""


PRICE_LINE_RE = re.compile(r"\$([0-9]+(?:\.[0-9]+)?)\s*/\s*1M tokens", re.IGNORECASE)


def _extract_lines(html: str) -> List[str]:
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text("\n", strip=True)
    return [line.strip() for line in text.splitlines() if line.strip()]


def _parse_prices(lines: Iterable[str]) -> Dict[str, ModelPrice]:
    model_prices: Dict[str, ModelPrice] = {}
    current_model: str | None = None

    for line in lines:
        if line.upper().startswith("GPT-") and len(line) < 80:
            current_model = line.lower().replace(" ", "-")
            model_prices.setdefault(
                current_model,
                ModelPrice(model=current_model, input_per_1m=None, cached_input_per_1m=None, output_per_1m=None),
            )
            continue

        if not current_model:
            continue

        if line.lower().startswith("input:"):
            match = PRICE_LINE_RE.search(line)
            if match:
                model_prices[current_model].input_per_1m = float(match.group(1))
        elif line.lower().startswith("cached input:"):
            match = PRICE_LINE_RE.search(line)
            if match:
                model_prices[current_model].cached_input_per_1m = float(match.group(1))
        elif line.lower().startswith("output:"):
            match = PRICE_LINE_RE.search(line)
            if match:
                model_prices[current_model].output_per_1m = float(match.group(1))

    # fallback defaults for common codex model IDs
    fallback = {
        "gpt-5.4": (2.5, 0.25, 15.0),
        "gpt-5.4-mini": (0.75, 0.075, 4.5),
        "gpt-5.4-nano": (0.2, 0.02, 1.25),
        "gpt-5.3-codex": (1.75, 0.175, 14.0),
        "gpt-5.2-codex": (1.75, 0.175, 14.0),
    }

    for model, (i, c, o) in fallback.items():
        model_prices.setdefault(model, ModelPrice(model=model, input_per_1m=i, cached_input_per_1m=c, output_per_1m=o, notes="fallback"))

    return model_prices


def fetch_pricing_snapshot() -> tuple[str, datetime, str, List[ModelPrice], str]:
    captured_at = datetime.now(timezone.utc)
    source_status = "live"
    try:
        response = httpx.get(settings.pricing_source_url, timeout=15)
        response.raise_for_status()
        html = response.text
        raw_hash = hashlib.sha256(html.encode("utf-8")).hexdigest()
        lines = _extract_lines(html)
        parsed = _parse_prices(lines)
    except Exception:
        raw_hash = "fallback"
        source_status = "fallback"
        parsed = _parse_prices([])

    snapshot_id = f"pricing-{captured_at.strftime('%Y%m%d%H%M%S')}-{raw_hash[:8]}"
    return snapshot_id, captured_at, raw_hash, sorted(parsed.values(), key=lambda x: x.model), source_status
