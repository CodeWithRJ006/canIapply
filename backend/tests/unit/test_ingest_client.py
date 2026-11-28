import json
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import respx

from app.ingest.client import GreenhouseClient, LeverClient, fetch_with_retry
from app.ingest.html import html_to_text


def test_html_to_text_paragraphs_and_lists() -> None:
    html_doc = """
    <html>
      <head><style>.bad { color: red; }</style></head>
      <body>
        <h1>Job Title</h1>
        <p>First paragraph with <b>bold</b> text.</p>
        <script>console.log("secret");</script>
        <ul>
          <li>Skill One</li>
          <li>Skill Two &amp; Three</li>
        </ul>
        <div>Footer note</div>
      </body>
    </html>
    """
    text = html_to_text(html_doc)
    assert "Job Title" in text
    assert "First paragraph with bold text." in text
    assert ".bad" not in text
    assert "console.log" not in text
    assert "• Skill One" in text
    assert "• Skill Two & Three" in text
    assert "Footer note" in text


def test_greenhouse_mapping_fixture() -> None:
    fixture_path = Path("tests/fixtures/greenhouse_sample.json")
    with open(fixture_path, encoding="utf-8") as f:
        data = json.load(f)

    raw_job = data["jobs"][0]
    normalized = GreenhouseClient.normalize_job(raw_job)

    assert normalized.source_job_id == str(raw_job["id"])
    assert normalized.title == raw_job["title"]
    assert normalized.location_raw == raw_job["location"]["name"]
    assert normalized.url == raw_job["absolute_url"]
    assert len(normalized.description_text) > 0
    # Must have converted HTML without tags
    assert "<h2" not in normalized.description_text
    assert "&lt;" not in normalized.description_text


def test_lever_mapping_fixture() -> None:
    fixture_path = Path("tests/fixtures/lever_sample.json")
    with open(fixture_path, encoding="utf-8") as f:
        data = json.load(f)

    raw_job = data[0]
    normalized = LeverClient.normalize_job(raw_job)

    assert normalized.source_job_id == str(raw_job["id"])
    assert normalized.title == raw_job["text"]
    assert normalized.location_raw == raw_job["categories"]["location"]
    assert normalized.url == raw_job["hostedUrl"]
    assert len(normalized.description_text) > 0
    # Lists should be converted
    assert "What You'll Do" in normalized.description_text
    assert "• " in normalized.description_text


@respx.mock
def test_fetch_with_retry_429_then_success() -> None:
    url = "https://example.com/api"
    mock_sleep = MagicMock()

    respx.get(url).mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "2"}),
            httpx.Response(200, json={"status": "ok"}),
        ]
    )

    resp = fetch_with_retry(url, sleep_fn=mock_sleep)
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
    # Assert sleep called with Retry-After value
    assert mock_sleep.call_count == 1
    assert mock_sleep.call_args[0][0] >= 2.0


@respx.mock
def test_fetch_with_retry_500_exponential_backoff() -> None:
    url = "https://example.com/api500"
    mock_sleep = MagicMock()

    respx.get(url).mock(
        side_effect=[
            httpx.Response(500),
            httpx.Response(503),
            httpx.Response(200, json={"status": "recovered"}),
        ]
    )

    resp = fetch_with_retry(url, sleep_fn=mock_sleep)
    assert resp.status_code == 200
    assert resp.json() == {"status": "recovered"}
    assert mock_sleep.call_count == 2
