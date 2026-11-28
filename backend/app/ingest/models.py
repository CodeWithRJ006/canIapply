import datetime
from dataclasses import dataclass


@dataclass(frozen=True)
class NormalizedJob:
    source_job_id: str
    title: str
    location_raw: str
    url: str
    description_text: str
    posted_at: datetime.datetime | None
