from codex_dashboard_backend.ingest.pricing import _parse_prices


def test_parse_prices_from_lines():
    lines = [
        'GPT-5.4',
        'Input: $2.50 / 1M tokens',
        'Cached input: $0.25 / 1M tokens',
        'Output: $15.00 / 1M tokens',
    ]
    parsed = _parse_prices(lines)
    assert 'gpt-5.4' in parsed
    assert parsed['gpt-5.4'].input_per_1m == 2.5
    assert parsed['gpt-5.4'].cached_input_per_1m == 0.25
    assert parsed['gpt-5.4'].output_per_1m == 15.0
