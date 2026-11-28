import datetime
import html
import time
from collections.abc import Callable
from typing import Any

import httpx
import structlog

from app.ingest.html import html_to_text
from app.ingest.models import NormalizedJob

logger = structlog.get_logger()

DEFAULT_USER_AGENT = "CanIApply/0.1 (+https://github.com/CodeWithRJ006/canIapply)"


def fetch_with_retry(
    url: str,
    headers: dict[str, str] | None = None,
    timeout: float = 15.0,
    max_retries: int = 3,
    client: httpx.Client | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> httpx.Response:
    request_headers = {"User-Agent": DEFAULT_USER_AGENT}
    if headers:
        request_headers.update(headers)

    own_client = False
    if client is None:
        client = httpx.Client(timeout=timeout)
        own_client = True

    try:
        last_response: httpx.Response | None = None
        for attempt in range(max_retries + 1):
            try:
                response = client.get(url, headers=request_headers)
                if response.status_code not in (429, 500, 502, 503, 504):
                    response.raise_for_status()
                    return response

                last_response = response
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code not in (429, 500, 502, 503, 504):
                    raise
                last_response = exc.response
            except httpx.TransportError:
                if attempt == max_retries:
                    raise
                wait_time = 0.5 * (2**attempt)
                sleep_fn(wait_time)
                continue

            if attempt == max_retries:
                if last_response is not None:
                    last_response.raise_for_status()
                break

            # Calculate backoff or honor Retry-After
            wait_time = 0.5 * (2**attempt)
            if last_response is not None and "Retry-After" in last_response.headers:
                try:
                    retry_after = float(last_response.headers["Retry-After"])
                    wait_time = max(wait_time, retry_after)
                except (ValueError, TypeError):
                    pass

            sleep_fn(wait_time)

        if last_response is not None:
            last_response.raise_for_status()
            return last_response
        raise httpx.HTTPError(f"Failed to fetch {url}")
    finally:
        if own_client:
            client.close()


class GreenhouseClient:
    def __init__(
        self,
        client: httpx.Client | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.client = client
        self.sleep_fn = sleep_fn

    def fetch_jobs(self, token: str) -> list[NormalizedJob]:
        url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"
        response = fetch_with_retry(url, client=self.client, sleep_fn=self.sleep_fn)
        data = response.json()
        raw_jobs: list[dict[str, Any]] = data.get("jobs", [])
        return [self.normalize_job(raw) for raw in raw_jobs]

    @staticmethod
    def normalize_job(raw: dict[str, Any]) -> NormalizedJob:
        source_job_id = str(raw.get("id"))
        title = (raw.get("title") or "").strip()

        location_obj = raw.get("location")
        if isinstance(location_obj, dict):
            location_raw = (location_obj.get("name") or "").strip()
        elif isinstance(location_obj, str):
            location_raw = location_obj.strip()
        else:
            location_raw = ""

        url = (raw.get("absolute_url") or "").strip()

        raw_content = raw.get("content") or ""
        # Greenhouse content is HTML-escaped HTML: unescape first, then convert
        unescaped_html = html.unescape(raw_content)
        description_text = html_to_text(unescaped_html)

        posted_at: datetime.datetime | None = None
        # Greenhouse provides updated_at or first_published
        published_str = raw.get("first_published") or raw.get("updated_at")
        if published_str:
            try:
                posted_at = datetime.datetime.fromisoformat(published_str)
            except Exception:
                posted_at = None

        return NormalizedJob(
            source_job_id=source_job_id,
            title=title,
            location_raw=location_raw,
            url=url,
            description_text=description_text,
            posted_at=posted_at,
        )


class LeverClient:
    def __init__(
        self,
        client: httpx.Client | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.client = client
        self.sleep_fn = sleep_fn

    def fetch_jobs(self, token: str) -> list[NormalizedJob]:
        url = f"https://api.lever.co/v0/postings/{token}?mode=json"
        response = fetch_with_retry(url, client=self.client, sleep_fn=self.sleep_fn)
        raw_jobs: list[dict[str, Any]] = response.json()
        return [self.normalize_job(raw) for raw in raw_jobs]

    @staticmethod
    def normalize_job(raw: dict[str, Any]) -> NormalizedJob:
        source_job_id = str(raw.get("id"))
        title = (raw.get("text") or "").strip()

        categories = raw.get("categories") or {}
        location_raw = (categories.get("location") or "").strip()

        url = (raw.get("hostedUrl") or raw.get("applyUrl") or "").strip()

        # Build description from plain text / description, list sections, and additional text
        desc_parts: list[str] = []

        # 1. Main description
        raw_desc = raw.get("description") or raw.get("descriptionPlain") or ""
        text_desc = html_to_text(raw_desc)
        if text_desc:
            desc_parts.append(text_desc)

        # 2. Lists sections
        lists: list[dict[str, Any]] = raw.get("lists") or []
        for lst in lists:
            header = (lst.get("text") or "").strip()
            content = lst.get("content") or ""
            cleaned_content = html_to_text(content)
            if header and cleaned_content:
                desc_parts.append(f"{header}\n{cleaned_content}")
            elif cleaned_content:
                desc_parts.append(cleaned_content)

        # 3. Additional text
        additional = raw.get("additionalPlain") or raw.get("additional") or ""
        text_additional = html_to_text(additional)
        if text_additional:
            desc_parts.append(text_additional)

        description_text = "\n\n".join(desc_parts).strip()

        posted_at: datetime.datetime | None = None
        created_at_ms = raw.get("createdAt")
        if created_at_ms and isinstance(created_at_ms, (int, float)):
            try:
                posted_at = datetime.datetime.fromtimestamp(created_at_ms / 1000.0, tz=datetime.UTC)
            except Exception:
                posted_at = None

        return NormalizedJob(
            source_job_id=source_job_id,
            title=title,
            location_raw=location_raw,
            url=url,
            description_text=description_text,
            posted_at=posted_at,
        )
