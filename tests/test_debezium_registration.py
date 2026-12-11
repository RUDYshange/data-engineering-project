
import json
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

import pytest

from scripts import register_debezium_connector as registration

CONNECT_URL = "http://localhost:18083"
PASSWORD = "test-debezium-password"


def make_response(status=200):
    """Create a mock HTTP response."""
    response = MagicMock()
    response.status = status
    response.read.return_value = b"{}"
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    return response


def test_load_env_file_loads_missing_variables(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# Test configuration\n"
        "DEBEZIUM_PASSWORD=file-password\n"
        'KAFKA_CONNECT_URL="http://connect:8083"\n',
        encoding="utf-8",
    )

    monkeypatch.delenv("DEBEZIUM_PASSWORD", raising=False)
    monkeypatch.delenv("KAFKA_CONNECT_URL", raising=False)

    registration.load_env_file(env_file)

    assert registration.os.environ["DEBEZIUM_PASSWORD"] == "file-password"
    assert registration.os.environ["KAFKA_CONNECT_URL"] == (
        "http://connect:8083"
    )


def test_load_env_file_does_not_override_existing_variables(
    tmp_path, monkeypatch
):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DEBEZIUM_PASSWORD=file-password\n",
        encoding="utf-8",
    )

    monkeypatch.setenv("DEBEZIUM_PASSWORD", "existing-password")

    registration.load_env_file(env_file)

    assert registration.os.environ["DEBEZIUM_PASSWORD"] == (
        "existing-password"
    )


def test_load_env_file_rejects_missing_file(tmp_path):
    missing_file = tmp_path / "missing.env"

    with pytest.raises(FileNotFoundError):
        registration.load_env_file(missing_file)


def test_build_connector_config_includes_three_crm_tables(monkeypatch):
    monkeypatch.setenv("DEBEZIUM_PASSWORD", PASSWORD)

    payload = registration.build_connector_config()
    config = payload["config"]

    assert payload["name"] == "crm-postgres-connector"
    assert config["connector.class"] == (
        "io.debezium.connector.postgresql.PostgresConnector"
    )
    assert config["plugin.name"] == "pgoutput"
    assert config["database.password"] == PASSWORD
    assert config["database.dbname"] == "wtc_prod"
    assert config["publication.name"] == "dbz_publication"

    assert config["table.include.list"] == (
        "crm_system.accounts,"
        "crm_system.addresses,"
        "crm_system.devices"
    )


def test_build_connector_config_requires_password(monkeypatch):
    monkeypatch.delenv("DEBEZIUM_PASSWORD", raising=False)

    with pytest.raises(
        ValueError,
        match="DEBEZIUM_PASSWORD is not configured",
    ):
        registration.build_connector_config()


def test_connector_exists_returns_true_when_registered():
    with patch.object(
        registration,
        "urlopen",
        return_value=make_response(200),
    ) as mocked_urlopen:
        result = registration.connector_exists(CONNECT_URL)

    request = mocked_urlopen.call_args.args[0]

    assert result is True
    assert request.get_method() == "GET"
    assert request.full_url == (
        f"{CONNECT_URL}/connectors/crm-postgres-connector"
    )


def test_connector_exists_returns_false_for_http_404():
    error = HTTPError(
        f"{CONNECT_URL}/connectors/crm-postgres-connector",
        404,
        "Not Found",
        None,
        None,
    )

    with patch.object(
        registration,
        "urlopen",
        side_effect=error,
    ):
        result = registration.connector_exists(CONNECT_URL)

    assert result is False


def test_register_connector_uses_post_for_new_connector():
    payload = {
        "name": "crm-postgres-connector",
        "config": {"plugin.name": "pgoutput"},
    }

    not_found = HTTPError(
        f"{CONNECT_URL}/connectors/crm-postgres-connector",
        404,
        "Not Found",
        None,
        None,
    )

    responses = [
        not_found,
        make_response(201),
    ]

    with patch.object(
        registration,
        "urlopen",
        side_effect=responses,
    ) as mocked_urlopen:
        registration.register_connector(payload, CONNECT_URL)

    get_request = mocked_urlopen.call_args_list[0].args[0]
    post_request = mocked_urlopen.call_args_list[1].args[0]

    assert get_request.get_method() == "GET"
    assert post_request.get_method() == "POST"
    assert post_request.full_url == f"{CONNECT_URL}/connectors"
    assert json.loads(post_request.data.decode("utf-8")) == payload


def test_register_connector_uses_put_for_existing_connector():
    payload = {
        "name": "crm-postgres-connector",
        "config": {"plugin.name": "pgoutput"},
    }

    responses = [
        make_response(200),
        make_response(200),
    ]

    with patch.object(
        registration,
        "urlopen",
        side_effect=responses,
    ) as mocked_urlopen:
        registration.register_connector(payload, CONNECT_URL)

    get_request = mocked_urlopen.call_args_list[0].args[0]
    put_request = mocked_urlopen.call_args_list[1].args[0]

    assert get_request.get_method() == "GET"
    assert put_request.get_method() == "PUT"
    assert put_request.full_url == (
        f"{CONNECT_URL}/connectors/"
        "crm-postgres-connector/config"
    )
    assert json.loads(put_request.data.decode("utf-8")) == (
        payload["config"]
    )


def test_registration_logs_connector_name_without_password():
    payload = {
        "name": "crm-postgres-connector",
        "config": {
            "plugin.name": "pgoutput",
            "database.password": PASSWORD,
        },
    }

    responses = [
        make_response(200),
        make_response(200),
    ]

    with (
        patch.object(registration, "urlopen", side_effect=responses),
        patch.object(registration.logger, "info") as mocked_log,
    ):
        registration.register_connector(payload, CONNECT_URL)

    mocked_log.assert_called_once()

    log_arguments = repr(mocked_log.call_args)

    assert "crm-postgres-connector" in log_arguments
    assert PASSWORD not in log_arguments


def test_connector_uses_agreed_topic_prefix(monkeypatch):
    monkeypatch.setenv("DEBEZIUM_PASSWORD", PASSWORD)
    monkeypatch.delenv("DEBEZIUM_TOPIC_PREFIX", raising=False)

    payload = registration.build_connector_config()

    assert payload["config"]["topic.prefix"] == "wtc_prod_crm"
