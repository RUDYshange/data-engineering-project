import os
from datetime import datetime
from typing import Any

from cassandra import (
    AuthenticationFailed,
    OperationTimedOut,
    ReadTimeout,
    Unavailable,
)
from cassandra.cluster import Cluster, NoHostAvailable
from cassandra.connection import ConnectionException

from shared.json_logging import get_json_logger


logger = get_json_logger(__name__)

SELECT_USAGE_CQL = """
    SELECT
        category,
        usage_type,
        total,
        measure,
        raw_total,
        raw_measure,
        wak_total,
        start_time
    FROM subscriber_usage
    WHERE msisdn = ?
    AND start_time >= ?
    AND start_time <= ?
"""


SCYLLA_ERRORS = (
    AuthenticationFailed,
    ConnectionException,
    NoHostAvailable,
    OperationTimedOut,
    ReadTimeout,
    Unavailable,
)


class ScyllaUnavailableError(Exception):
    """Raised when ScyllaDB cannot be reached or queried."""


class ScyllaUsageRepository:

    def __init__(
        self,
        hosts: list[str] | None = None,
        port: int | None = None,
        keyspace: str | None = None,
        session: Any = None,
    ):
        self.hosts = hosts if hosts is not None else [
            host.strip()
            for host in os.getenv(
                "SCYLLA_HOSTS", "localhost"
            ).split(",")
            if host.strip()
        ]

        self.port = (
            port if port is not None
            else int(os.getenv("SCYLLA_PORT", "9042"))
        )

        self.keyspace = (
            keyspace
            or os.getenv("SCYLLA_KEYSPACE", "wtc_hvs")
        )

        self._cluster = None
        self._session = session
        self._prepared_query = None

    def connect(self):
        """Establish a connection and prepare the SELECT query."""

        if self._session is None:
            self._cluster = Cluster(
                self.hosts,
                port=self.port,
            )

            self._session = self._cluster.connect(
                self.keyspace
            )

        if self._prepared_query is None:
            self._prepared_query = self._session.prepare(
                SELECT_USAGE_CQL
            )

    def fetch_usage(
        self,
        msisdn: str,
        start_time: datetime,
        end_time: datetime,
    ) -> list:

        try:
            self.connect()

            rows = self._session.execute(
                self._prepared_query,
                (
                    msisdn,
                    start_time,
                    end_time,
                ),
            )

            return list(rows)

        except SCYLLA_ERRORS as exc:
            self.close()

            logger.exception(
                "ScyllaDB usage query failed",
                extra={
                    "event_type": "scylla_query_failed",
                },
            )

            raise ScyllaUnavailableError(
                "ScyllaDB is currently unavailable"
            ) from exc

    def close(self):
        """Close the cluster connection."""

        if self._cluster is not None:
            self._cluster.shutdown()
            self._cluster = None

        self._session = None
        self._prepared_query = None


_repository = None


def get_usage_repository():
    """Return a reusable ScyllaDB repository."""

    global _repository

    if _repository is None:
        _repository = ScyllaUsageRepository()

    return _repository


def close_usage_repository():
    """Close the shared repository during application shutdown."""

    global _repository

    if _repository is not None:
        _repository.close()
        _repository = None
