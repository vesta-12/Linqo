"""Public report/analytics models from contract revision 5a995db (no worker code)."""
from datetime import date
from typing import Annotated, Literal

from pydantic import Field, StrictInt, field_validator, model_validator
from .schemas import Code, UUID4, UTC, StrictModel

Count = Annotated[StrictInt, Field(ge=0, le=2**63-1)]


class DailyCount(StrictModel):
    date: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]
    clicks: Count

    @field_validator("date")
    @classmethod
    def valid_date(cls, value):
        date.fromisoformat(value)
        return value


class Analytics(StrictModel):
    code: Code
    total_clicks: Count
    daily_clicks: Annotated[list[DailyCount], Field(max_length=10000)]
    as_of: UTC
    last_processed_at: UTC | None
    served_by: str

    @model_validator(mode="after")
    def coherent_snapshot(self):
        dates = [item.date for item in self.daily_clicks]
        if dates != sorted(set(dates)) or sum(item.clicks for item in self.daily_clicks) != self.total_clicks:
            raise ValueError("Inconsistent analytics snapshot")
        return self


class ReportRequest(StrictModel):
    format: Literal["csv"]


class ReportPayload(StrictModel):
    job_id: UUID4
    code: Code
    format: Literal["csv"]
    requested_at: UTC


class ReportRequested(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    event_type: Literal["report.requested"] = "report.requested"
    event_id: UUID4
    occurred_at: UTC
    correlation_id: UUID4
    payload: ReportPayload

    @model_validator(mode="after")
    def stable_identity(self):
        if self.event_id != self.payload.job_id or self.occurred_at != self.payload.requested_at:
            raise ValueError("Inconsistent report event")
        return self


class ReportAccepted(StrictModel):
    job_id: UUID4
    code: Code
    status_url: str
    served_by: str


class ReportPending(StrictModel):
    job_id: UUID4
    code: Code
    status: Literal["pending"]
    requested_at: UTC
    updated_at: UTC
    served_by: str


class ReportProcessing(ReportPending):
    status: Literal["processing"]
    started_at: UTC


class ReportCompleted(ReportPending):
    status: Literal["completed"]
    completed_at: UTC
    snapshot_at: UTC
    object_key: str
    download_url: str


class ReportFailure(StrictModel):
    code: Literal["REPORT_PROCESSING_FAILED", "REPORT_RETRY_EXHAUSTED"]
    message: Annotated[str, Field(min_length=1, max_length=256)]


class ReportFailed(ReportPending):
    status: Literal["failed"]
    failed_at: UTC
    error: ReportFailure


ReportJob = Annotated[ReportPending | ReportProcessing | ReportCompleted | ReportFailed, Field(discriminator="status")]
