from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

API_TIMESTAMP_FORMAT = "%Y%m%d%H%M%S"


def parse_api_timestamp(value: str) -> datetime:
    """Convert a 14-digit API timestamp into a datetime object."""
    return datetime.strptime(value, API_TIMESTAMP_FORMAT)


def format_api_timestamp(value: datetime) -> str:
    """Convert a datetime object into the 14-digit API format."""
    return value.strftime(API_TIMESTAMP_FORMAT)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UsageRequest(StrictModel):
    msisdn: str

    start_time: str = Field(
        pattern=r"^[0-9]{14}$"
    )

    end_time: str = Field(
        pattern=r"^[0-9]{14}$"
    )

    @field_validator("msisdn")
    @classmethod
    def validate_msisdn(cls, value: str) -> str:
        if not (
            value.isascii()
            and value.isdigit()
            and 10 <= len(value) <= 15
        ):
            raise ValueError(
                "must contain 10 to 15 digits only"
            )

        return value

    @field_validator("start_time", "end_time")
    @classmethod
    def validate_timestamps(cls, value: str) -> str:
        try:
            parse_api_timestamp(value)

        except ValueError as exc:
            raise ValueError(
                "must be a real date and time in "
                "YYYYMMDDHHMMSS format"
            ) from exc

        return value

    @model_validator(mode="after")
    def validate_time_range(self):
        start = parse_api_timestamp(self.start_time)
        end = parse_api_timestamp(self.end_time)

        if start > end:
            raise ValueError(
                "start_time must be earlier than "
                "or equal to end_time"
            )

        return self


class UsageItem(StrictModel):
    category: Literal["data", "call"]
    usage_type: str = Field(min_length=1)
    total: int | float = Field(ge=0)
    measure: Literal["bytes", "seconds", "WAK"]
    wak_total: int | float | None = Field(default=None, ge=0)
    start_time: str = Field(
        pattern=r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$"
    )

    @field_validator("start_time")
    @classmethod
    def validate_usage_timestamp(cls, value: str) -> str:
        try:
            datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
        except ValueError as exc:
            raise ValueError(
                "start_time must be a valid date in YYYY-MM-DD HH:MM:SS format"
            ) from exc
        return value


class UsageResponse(StrictModel):
    msisdn: str = Field(min_length=1, pattern=r"^\S+$")
    start_time: str = Field(pattern=r"^\d{14}$")
    end_time: str = Field(pattern=r"^\d{14}$")
    usage: list[UsageItem] = Field(min_length=1)

    @field_validator("start_time", "end_time")
    @classmethod
    def validate_request_timestamp(cls, value: str) -> str:
        try:
            parse_api_timestamp(value)
        except ValueError as exc:
            raise ValueError(
                "Timestamp must be a valid date in YYYYMMDDHHMMSS format"
            ) from exc
        return value

    @model_validator(mode="after")
    def validate_time_range(self):
        start = parse_api_timestamp(self.start_time)
        end = parse_api_timestamp(self.end_time)
        if start > end:
            raise ValueError("start_time cannot be later than end_time")
        return self
