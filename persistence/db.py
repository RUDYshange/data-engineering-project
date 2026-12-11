import os
from pathlib import Path

from dotenv import load_dotenv
from psycopg2.pool import ThreadedConnectionPool

from shared.json_logging import get_json_logger


logger = get_json_logger(__name__)

# Locate and load the project's root .env file.
PROJECT_ROOT = Path(__file__).resolve().parents[1]

load_dotenv(PROJECT_ROOT / ".env")


def create_connection_pool():
    """Create a reusable pool of PostgreSQL connections."""

    minconn = int(os.getenv("DB_POOL_MIN", "1"))
    maxconn = int(os.getenv("DB_POOL_MAX", "5"))

    required_variables = (
        "DB_HOST",
        "DB_USER",
        "DB_PASSWORD",
    )

    missing_variables = [
        variable
        for variable in required_variables
        if not os.getenv(variable)
    ]

    if missing_variables:
        raise ValueError(
            "Missing required database environment variables: "
            + ", ".join(missing_variables)
        )

    pool = ThreadedConnectionPool(
        minconn=minconn,
        maxconn=maxconn,
        host=os.environ["DB_HOST"],
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.getenv("DB_NAME", "wtc_analytics"),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
    )

    logger.info(
        "PostgreSQL connection pool created",
        extra={
            "event_type": "database_pool_created",
            "min_connections": minconn,
            "max_connections": maxconn,
        },
    )

    return pool
