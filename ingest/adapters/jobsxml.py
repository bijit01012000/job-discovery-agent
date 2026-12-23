"""LAYER 1. Career sites that publish every posting as one XML feed.

    GET https://{host}/jobs/xml/?rss=true

Token: the host, e.g. "careers.servicenow.com". Found 2026-12-24, when
ServiceNow left SmartRecruiters (which kept answering 200 with no postings).
The site links the feed itself and its robots.txt allows everything.

One response holds the whole world (ServiceNow: 1,048 postings, 8 MB) with full
descriptions; location parameters are ignored, so the India rows are picked
here. `date` is a calendar day, so posted_at_precision is "date".
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import timezone
from email.utils import parsedate_to_datetime

import requests

from ..http import session
from ..models import BoardFetchError, RawJob
from ..normalize import clean_text, html_to_text


def _get(url: str) -> bytes:
    try:
        resp = session().get(url, timeout=60, headers={"Accept": "application/xml"})
    except requests.RequestException as exc:
        raise BoardFetchError(f"{type(exc).__name__}: {exc}", transient=True) from exc
    if resp.status_code == 404:
        raise BoardFetchError("feed not found (404) — the careers site may have changed")
    if resp.status_code != 200:
        raise BoardFetchError(f"http {resp.status_code}",
                              transient=resp.status_code == 429 or resp.status_code >= 500)
    return resp.content


def _day(value: str | None):
    try:
        d = parsedate_to_datetime(value or "")
    except (TypeError, ValueError):
        return None
    return d.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=timezone.utc)


class JobsXmlAdapter:
    ats_name = "jobsxml"

    def fetch(self, board_token: str) -> list[RawJob]:
        host = board_token.strip()
        if not host or "/" in host:
            raise BoardFetchError(f"jobsxml token must be a host name, got {board_token!r}")
        try:
            root = ET.fromstring(_get(f"https://{host}/jobs/xml/?rss=true"))
        except ET.ParseError as exc:
            raise BoardFetchError(f"feed is not valid XML: {exc}", transient=True) from exc
        rows = root.findall("job")
        # An empty feed is a broken or abandoned one, never "no jobs worldwide".
        # Staying quiet about that is how the SmartRecruiters board was lost.
        if not rows:
            raise BoardFetchError("feed holds no postings at all")

        out: list[RawJob] = []
        for row in rows:
            def text(tag: str) -> str:
                return clean_text(row.findtext(tag) or "")

            if text("country").lower() != "india" or not text("requisitionid"):
                continue
            place = [p for p in (text("city"), text("state"), "India") if p]
            if text("remotetype"):
                place.append(text("remotetype"))
            posted = _day(row.findtext("date"))
            out.append(RawJob(
                ats_job_id=text("requisitionid"),
                title=text("title"),
                location=", ".join(place),
                description=clean_text(html_to_text(row.findtext("description") or "")),
                absolute_url=text("url"),
                posted_at=posted,
                posted_at_precision="date" if posted else None,
                raw={"category": text("category"), "type": text("jobtype")},
            ))
        return out
