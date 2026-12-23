"""官方文档的 Markdown 表格 → 型号 + 价格 (型号名是编的)。"""
from __future__ import annotations

import pytest

from scrapers import claude_scraper as cs

PRICING = """
| Model | Base input tokens | 5m cache writes | 1h cache writes | Cache hits and refreshes | Output tokens |
| :---- | :---- | :---- | :---- | :---- | :---- |
| Claude Quill 9.7 | $4 / MTok | $5 / MTok | $8 / MTok | $0.20 / MTok<sup>2</sup> | $20 / MTok |
| Claude Quill 9 | $5 / MTok | $6.25 / MTok | $10 / MTok | $0.50 / MTok | $25 / MTok |
| Claude Pebble 9.5 (for prompts up to 100,000 tokens) | $0.10 / MTok | $0.125 / MTok | $0.20 / MTok | $0.01 / MTok | $0.50 / MTok |
| Claude Pebble 9.5 (for prompts over 100,000 tokens) | $0.50 / MTok | $0.625 / MTok | $1 / MTok | $0.05 / MTok | $2.50 / MTok |
| Claude Myth 9 ([limited availability](https://example.com/x)) | $8 / MTok | $10 / MTok | $16 / MTok | $0.20 / MTok | $40 / MTok |
| Claude Quill 4.5 ([retired, except on X](https://example.com/y)) | $3 / MTok | $3.75 / MTok | $6 / MTok | $0.30 / MTok | $15 / MTok |
| Claude Quill 4 | $3 / MTok | $3.75 / MTok | $6 / MTok | $0.30 / MTok | $15 / MTok |

Batch:

| Model | Batch input | Batch output |
| --- | --- | --- |
| Claude Quill 9.7 | $2 / MTok | $10 / MTok |
"""
MODELS = """
| Feature | Claude Quill 9.7 | Claude Pebble 9.5 |
| :---- | :---- | :---- |
| [Context window](https://example.com) | 1M tokens | 1M tokens |

| Model | Capabilities: Context window | Capabilities: Max output | Base tokens: Input |
| :---- | :---- | :---- | :---- |
| [Claude Quill 9.7](https://example.com/q) | 1M tokens | 128K tokens | $4 / MTok |
| [Claude Pebble 9.5](https://example.com/p) | 200K tokens | 64K tokens | From $0.10 / MTok |
"""


@pytest.fixture
def scraper(monkeypatch):
    s = cs.ClaudeScraper()
    pages = {cs.PRICING_MD_URL: PRICING, cs.MODELS_MD_URL: MODELS}
    monkeypatch.setattr(s, "_fetch_requests", lambda url, timeout=30: pages.get(url))
    monkeypatch.setattr(s, "fetch", lambda url, force_playwright=False: None)
    return s


def test_pricing_table(scraper):
    p = scraper.scrape_pricing()
    assert set(p) == {"claude-quill-9-7", "claude-quill-9", "claude-pebble-9-5"}   # 限量 / 退役 / 4.0 的不收
    q = p["claude-quill-9-7"]
    assert (q["input_per_1m_tokens"], q["output_per_1m_tokens"], q["cache_write_per_1m_tokens"],
            q["cache_read_per_1m_tokens"]) == (4.0, 20.0, 5.0, 0.2)               # 不是批量价, 脚注不算数字
    assert p["claude-pebble-9-5"]["input_per_1m_tokens"] == 0.1                    # 分段计价: 基础价


def test_new_model_is_complete_without_litellm(scraper):
    block = scraper.build_provider_data()
    m = next(x for x in block["models"] if x["model_id"] == "claude-quill-9-7")
    assert m["display_name"] == "Claude Quill 9.7" and m["context_window_tokens"] == 1_000_000
    assert m["pricing"]["output_per_1m_tokens"] == 20.0
    assert "image_understanding" in m["capabilities"] and "translation" in m["capabilities"]


def test_falls_back_to_the_web_page(monkeypatch):
    s = cs.ClaudeScraper()
    monkeypatch.setattr(s, "_fetch_requests", lambda url, timeout=30: "<html>moved</html>")
    monkeypatch.setattr(s, "fetch", lambda url, force_playwright=False: (
        "<table><tr><th>Model</th><th>Input</th><th>Output</th></tr>"
        "<tr><td>claude-quill-9-7</td><td>$4</td><td>$20</td></tr></table>"))
    assert s.scrape_pricing()["claude-quill-9-7"]["output_per_1m_tokens"] == 20.0


def test_transposed_table_cells_are_not_models(monkeypatch):
    s = cs.ClaudeScraper()
    monkeypatch.setattr(s, "_fetch_requests", lambda url, timeout=30: None)
    monkeypatch.setattr(s, "fetch", lambda url, force_playwright=False: (
        "<table><tr><th>Feature</th><th>Claude API ID</th></tr><tr><td>Latency</td><td>Fastest</td></tr>"
        "<tr><td>Context</td><td>200K tokens</td></tr><tr><td>ID</td><td>claude-quill-9-7</td></tr></table>"))
    assert set(s.scrape_models()) == {"claude-quill-9-7"}
