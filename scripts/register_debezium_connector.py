
import json
import os
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from shared.json_logging import get_json_logger

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"
CONNECTOR_NAME = "crm-postgres-connector"

logger = get_json_logger(__name__)


def load_env_file(path: Path) -> None:

    if not path.exists():
        raise FileNotFoundError(".env file was not found")

    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()

        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")

        if key and key not in os.environ:
            os.environ[key] = value


def build_connector_config() -> dict:

    password = os.getenv("DEBEZIUM_PASSWORD")

    if not password:
        raise ValueError("DEBEZIUM_PASSWORD is not configured")

    return {
        "name": CONNECTOR_NAME,
        "config": {
            "connector.class": (
                "io.debezium.connector.postgresql.PostgresConnector"
            ),
            "tasks.max": "1",
            "database.hostname": os.getenv(
                "DEBEZIUM_DB_HOST", "postgres"
            ),
            "database.port": os.getenv("DEBEZIUM_DB_PORT", "5432"),
            "database.user": os.getenv("DEBEZIUM_DB_USER", "debezium"),
            "database.password": password,
            "database.dbname": os.getenv(
                "DEBEZIUM_DB_NAME", "wtc_prod"
            ),

            "topic.prefix": os.getenv("DEBEZIUM_TOPIC_PREFIX", "wtc_prod_crm"),
            "plugin.name": "pgoutput",
            "publication.name": "dbz_publication",
            "publication.autocreate.mode": "disabled",
            "slot.name": "debezium_slot",
            "slot.drop.on.stop": "false",
            "snapshot.mode": "initial",
            "schema.include.list": "crm_system",
            "table.include.list": (
                "crm_system.accounts,"
                "crm_system.addresses,"
                "crm_system.devices"
            ),
        },
    }


def connector_exists(connect_url: str) -> bool:
    """Check whether the connector is already registered."""
    url = f"{connect_url}/connectors/{CONNECTOR_NAME}"
    request = Request(url, method="GET")

    try:
        with urlopen(request, timeout=15) as response:
            return response.status == 200
    except HTTPError as error:
        if error.code == 404:
            return False
        raise


def register_connector(payload: dict, connect_url: str) -> None:
    """Create or update the connector through Kafka Connect REST."""
    exists = connector_exists(connect_url)

    if exists:
        url = f"{connect_url}/connectors/{CONNECTOR_NAME}/config"
        body = json.dumps(payload["config"]).encode("utf-8")
        method = "PUT"
        action = "updated"
    else:
        url = f"{connect_url}/connectors"
        body = json.dumps(payload).encode("utf-8")
        method = "POST"
        action = "registered"

    request = Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method=method,
    )

    with urlopen(request, timeout=30) as response:
        response.read()

    logger.info(
        "Debezium connector %s successfully",
        action,
        extra={"connector": CONNECTOR_NAME},
    )


def main() -> int:
    try:
        load_env_file(ENV_FILE)

        connect_url = os.getenv(
            "KAFKA_CONNECT_URL",
            "http://localhost:18083",
        ).rstrip("/")

        payload = build_connector_config()
        register_connector(payload, connect_url)
        return 0

    except (OSError, ValueError, HTTPError, URLError) as error:
        logger.error(
            "Debezium connector registration failed",
            extra={
                "error_type": type(error).__name__,
                "error": str(error),
            },
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
