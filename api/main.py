import logging
import os
import secrets
from typing import Annotated
from pydantic import ValidationError
from api.schema import UsageRequest, UsageResponse, parse_api_timestamp
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from shared.json_logging import (
    configure_json_logging,
    get_json_logger,
)
from api.database import (
    ScyllaUsageRepository,
    ScyllaUnavailableError,
    get_usage_repository,
    close_usage_repository,
)

from fastapi import Depends, FastAPI, HTTPException, status, Query
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    close_usage_repository()

app = FastAPI(
    title="Usage API",
    description="API for retrieving customer usage information",
    version="0.1.0",
    lifespan=lifespan,
)

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):

    details = format_validation_errors(
        exc.errors()
    )

    logger.warning(
        "API request validation failed",
        extra={
            "event_type": "request_validation_failed",
            "path": request.url.path,
            "validation_errors": details,
        },
    )

    return JSONResponse(
        status_code=400,
        content={
            "detail": details,
        },
    )

security = HTTPBasic()

configure_json_logging()
logger = get_json_logger(__name__)


def authenticate_user(
    credentials: Annotated[
        HTTPBasicCredentials,
        Depends(security),
    ],
) -> str:
    expected_username = os.getenv("API_USERNAME")
    expected_password = os.getenv("API_PASSWORD")

    if not expected_username or not expected_password:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="API credentials are not configured",
        )

    username_correct = secrets.compare_digest(
        credentials.username.encode("utf-8"),
        expected_username.encode("utf-8"),
    )

    password_correct = secrets.compare_digest(
        credentials.password.encode("utf-8"),
        expected_password.encode("utf-8"),
    )

    if not (username_correct and password_correct):
        logger.warning(
            "API authentication failed",
            extra={
                "event_type": "authentication_failed",
            },
        )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Basic"},
        )

    logger.info(
        "API authentication successful",
        extra={
            "event_type": "authentication_success",
        },
    )

    return credentials.username


def format_scylla_timestamp(value: datetime) -> str:
    """
    Format a ScyllaDB timestamp as YYYY-MM-DD HH:MM:SS.
    ScyllaDB driver timestamps are interpreted as UTC.
    """

    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    else:
        value = value.astimezone(timezone.utc)

    return value.strftime("%Y-%m-%d %H:%M:%S")


def build_usage_item(row) -> dict:
    """
    Return raw usage (bytes or seconds) as total/measure, matching the
    published response format, and add the WAK cost as wak_total.
    Rows without raw values fall back to the stored total/measure.
    """
    raw_total = getattr(row, "raw_total", None)
    raw_measure = getattr(row, "raw_measure", None)

    item = {
        "category": row.category,
        "usage_type": row.usage_type,
        "total": raw_total if raw_total is not None else row.total,
        "measure": raw_measure or row.measure,
        "start_time": format_scylla_timestamp(row.start_time),
    }

    wak_total = getattr(row, "wak_total", None)
    if wak_total is not None:
        item["wak_total"] = wak_total

    return item


@app.get("/health")
def health_check(
    username: Annotated[str, Depends(authenticate_user)],
):
    logger.info(
        "API health check successful",
        extra={
            "event_type": "health_check",
        },
    )

    return {"status": "ok"}



@app.get(
    "/data_usage",
    response_model=UsageResponse,
    response_model_exclude_none=True,
)
def get_data_usage(
    msisdn: str = Query(...),
    start_time: str = Query(...),
    end_time: str = Query(...),
    username: str = Depends(authenticate_user),
    repository: ScyllaUsageRepository = Depends(
        get_usage_repository
    ),
):
    """
    Retrieve subscriber usage from ScyllaDB.
    """

    # 1. Validate the incoming API request.
    try:
        request = UsageRequest(
            msisdn=msisdn,
            start_time=start_time,
            end_time=end_time,
        )

    except ValidationError as exc:

        details = format_validation_errors(
            exc.errors()
        )

        logger.warning(
            "Usage request validation failed",
            extra={
                "event_type": "usage_request_validation_failed",
                "validation_errors": details,
            },
        )

        raise HTTPException(
            status_code=400,
            detail=details,
        ) from exc

    # 2. Convert API timestamps to UTC datetimes.
    db_start_time = parse_api_timestamp(
        request.start_time
    ).replace(tzinfo=timezone.utc)

    db_end_time = parse_api_timestamp(
        request.end_time
    ).replace(tzinfo=timezone.utc)

    # 3. Retrieve matching records from ScyllaDB.
    try:
        rows = repository.fetch_usage(
            msisdn=request.msisdn,
            start_time=db_start_time,
            end_time=db_end_time,
        )

    except ScyllaUnavailableError as exc:
        logger.warning(
            "Usage request failed because ScyllaDB is unavailable",
            extra={
                "event_type": "scylla_unavailable",
            },
        )

        raise HTTPException(
            status_code=503,
            detail="Usage storage is temporarily unavailable",
        ) from exc

    # 4. Return 404 if there are no matching records.
    if not rows:
        logger.info(
            "No matching usage records found",
            extra={
                "event_type": "usage_records_not_found",
            },
        )

        raise HTTPException(
            status_code=404,
            detail="No usage records found",
        )

    # 5. Convert ScyllaDB rows into the API response format.
    usage = [build_usage_item(row) for row in rows]

    # 6. Construct the final API response.
    response = {
        "msisdn": request.msisdn,
        "start_time": request.start_time,
        "end_time": request.end_time,
        "usage": usage,
    }

    logger.info(
        "Data usage response returned",
        extra={
            "event_type": "data_usage_response",
            "response_type": "scylla",
            "usage_count": len(usage),
        },
    )

    return response


def format_validation_errors(errors):
    """
    Convert Pydantic errors into messages that identify
    the invalid request parameter.
    """

    valid_parameters = (
        "msisdn",
        "start_time",
        "end_time",
    )

    details = []

    for error in errors:

        location = error.get("loc", ())

        parameter = next(
            (
                str(part)
                for part in reversed(location)
                if str(part) in valid_parameters
            ),
            None,
        )

        message = error.get(
            "msg",
            "Invalid value",
        )

        # Model-level validation errors can have an empty
        # location. Identify the parameter from the message.
        if parameter is None:
            parameter = next(
                (
                    name
                    for name in valid_parameters
                    if name in message
                ),
                "request",
            )

        details.append(
            f"{parameter}: {message}"
        )

    return details