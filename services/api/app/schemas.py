"""Contract 1.0.0 public link schemas and strict click.recorded 1.0 envelope."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StrictStr, field_validator
from .urls import destination_url

Code = Annotated[str, Field(pattern=r"^[A-Za-z0-9]{8}$", min_length=8, max_length=8)]
UUID4 = Annotated[str, Field(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")]
UTC = Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$")]

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

class CreateLink(StrictModel):
    original_url: Annotated[StrictStr, Field(min_length=1, max_length=2048)]
    _validate_url = field_validator("original_url")(destination_url)

class LinkResponse(StrictModel):
    code: Code
    original_url: str
    short_url: str
    created_at: UTC
    served_by: str

class ClickPayload(StrictModel):
    code: Code
    clicked_at: UTC

class ClickEvent(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    event_type: Literal["click.recorded"] = "click.recorded"
    event_id: UUID4
    occurred_at: UTC
    correlation_id: UUID4
    payload: ClickPayload
