import io
import json
import pytest
from unittest.mock import MagicMock
from cdr import sftp_poller

from cdr.sftp_poller import process_file, DIRECTORIES, load_cursor, save_cursor, process_and_mark_complete

def test_process_cdr_data_file():

    csv_content = (
        "msisdn,tower_id,up_bytes,down_bytes,data_type,"
        "ip_address,website_url,event_datetime\n"
        "27821234567,T001,500,1000,4G,192.168.1.1,"
        "example.com,2024-01-01T10:30:15.123456\n"
    )

    sftp = MagicMock()
    sftp.open.return_value = io.BytesIO(csv_content.encode("utf-8"))

    producer = MagicMock()
    producer.flush.return_value = 0

    config = DIRECTORIES["/sftp/cdr_data"]

    process_file(sftp, producer, "/sftp/cdr_data", "cdr_data_test.csv", config)

    producer.produce.assert_called_once()

    call = producer.produce.call_args

    assert call.kwargs["topic"] == "cdr-data-events"
    assert call.kwargs["key"] == b"27821234567"

    event = json.loads(call.kwargs["value"].decode("utf-8"))

    assert event["event_id"] == "cdr_data_test.csv:1"
    assert event["source_file"] == "cdr_data_test.csv"
    assert event["row_number"] == 1
    assert event["data"]["msisdn"] == "27821234567"

    producer.flush.assert_called_once_with(30)


def test_process_file_rejects_missing_columns():

    csv_content = (
        "msisdn,up_bytes,down_bytes\n"
        "27821234567,500,1000\n"
    )

    sftp = MagicMock()
    sftp.open.return_value = io.BytesIO(csv_content.encode("utf-8"))

    producer = MagicMock()
    producer.flush.return_value = 0

    config = DIRECTORIES["/sftp/cdr_data"]

    with pytest.raises(ValueError, match="missing columns"):

        process_file(
            sftp, 
            producer,
            "/sftp/cdr_data",
            "incomplete.csv",
            config
        )
    
    producer.produce.assert_not_called()


def test_process_cdr_voice_file():

    csv_content = (
        "msisdn,tower_id,call_type,dest_nr,"
        "call_duration_sec,start_time\n"
        "27821234567,T001,outgoing,27829876543,"
        "120,2024-01-01T11:30:15.123456\n"
    )

    sftp = MagicMock()
    sftp.open.return_value = io.BytesIO(csv_content.encode("utf-8"))

    producer = MagicMock()
    producer.flush.return_value = 0

    config = DIRECTORIES["/sftp/cdr_voice"]

    process_file(sftp, producer, "/sftp/cdr_voice", "cdr_voice_test.csv", config)

    producer.produce.assert_called_once()

    call = producer.produce.call_args

    assert call.kwargs["topic"] == "cdr-voice-events"
    assert call.kwargs["key"] == b"27821234567"

    event = json.loads(call.kwargs["value"].decode("utf-8"))

    assert event["event_id"] == "cdr_voice_test.csv:1"
    assert event["data"]["call_type"] == "outgoing"
    assert event["data"]["call_duration_sec"] == "120"

    producer.flush.assert_called_once_with(30)


def test_cursor_persists_completed_files(tmp_path, monkeypatch):

    cursor_path = tmp_path / "cursor.json"
    monkeypatch.setattr(sftp_poller, "CURSOR_FILE", str(cursor_path))

    completed_files = {
        "/sftp/cdr_data/file1.csv",
        "/sftp/cdr_voice/file2.csv",
    }

    save_cursor(completed_files)

    loaded_files = load_cursor()

    assert loaded_files == completed_files

def test_completed_file_is_skipped(tmp_path, monkeypatch):

    cursor_path = tmp_path / "cursor.json"
    monkeypatch.setattr(sftp_poller, "CURSOR_FILE", str(cursor_path))

    directory = "/sftp/cdr_data"
    filename = "already_processed.csv"
    file_id = f"{directory}/{filename}"

    processed_files = {file_id}

    sftp = MagicMock()
    producer = MagicMock()

    result = process_and_mark_complete(sftp, producer, directory, filename, DIRECTORIES[directory], processed_files)

    assert result is False
    sftp.open.assert_not_called()
    producer.produce.assert_not_called()



def test_failed_publishing_does_not_complete_file(
    tmp_path, monkeypatch
):
    cursor_path = tmp_path / "cursor.json"
    monkeypatch.setattr(
        sftp_poller,
        "CURSOR_FILE",
        str(cursor_path),
    )

    directory = "/sftp/cdr_data"
    filename = "failed.csv"

    processed_files = set()

    csv_content = (
        "msisdn,tower_id,up_bytes,down_bytes,data_type,"
        "ip_address,website_url,event_datetime\n"
        "27821234567,T001,500,1000,4G,192.168.1.1,"
        "example.com,2024-01-01T10:30:15.123456\n"
    )

    sftp = MagicMock()
    sftp.open.return_value = io.BytesIO(
        csv_content.encode("utf-8")
    )

    producer = MagicMock()
    producer.flush.return_value = 1

    with pytest.raises(
        RuntimeError,
        match="Kafka messages were not delivered",
    ):
        process_and_mark_complete(
            sftp,
            producer,
            directory,
            filename,
            DIRECTORIES[directory],
            processed_files,
        )

    file_id = f"{directory}/{filename}"

    assert file_id not in processed_files
    assert not cursor_path.exists()



def test_invalid_cdr_row_is_rejected_and_valid_row_is_published(
    tmp_path, monkeypatch
):
    reject_path = tmp_path / "rejected_rows.jsonl"
    monkeypatch.setattr(sftp_poller, "REJECT_FILE", str(reject_path))

    csv_content = (
        "msisdn,tower_id,up_bytes,down_bytes,data_type,"
        "ip_address,website_url,event_datetime\n"
        "27821234567,T001,500,1000,4G,192.168.1.1,"
        "example.com,2024-01-01T10:30:15.123456\n"
        "27821234568,T002,-50,1000,4G,192.168.1.2,"
        "example.com,2024-01-01T10:30:15.123456\n"
    )

    sftp = MagicMock()
    sftp.open.return_value = io.BytesIO(csv_content.encode("utf-8"))

    producer = MagicMock()
    producer.flush.return_value = 0

    process_file(
        sftp,
        producer,
        "/sftp/cdr_data",
        "mixed_rows.csv",
        DIRECTORIES["/sftp/cdr_data"],
    )

    producer.produce.assert_called_once()

    rejected = [
        json.loads(line)
        for line in reject_path.read_text(encoding="utf-8").splitlines()
    ]

    assert len(rejected) == 1
    assert rejected[0]["source_file"] == "mixed_rows.csv"
    assert rejected[0]["row_number"] == 2
    assert "up_bytes cannot be negative" in rejected[0]["reason"]

def test_reject_write_failure_does_not_complete_file(
    tmp_path, monkeypatch
):
    cursor_path = tmp_path / "cursor.json"
    reject_path = tmp_path / "reject_directory"

    monkeypatch.setattr(sftp_poller, "CURSOR_FILE", str(cursor_path))
    monkeypatch.setattr(sftp_poller, "REJECT_FILE", str(reject_path))

    reject_path.mkdir()

    directory = "/sftp/cdr_data"
    filename = "invalid_row.csv"

    csv_content = (
        "msisdn,tower_id,up_bytes,down_bytes,data_type,"
        "ip_address,website_url,event_datetime\n"
        "invalid,T001,500,1000,4G,192.168.1.1,"
        "example.com,2024-01-01T10:30:15.123456\n"
    )

    sftp = MagicMock()
    sftp.open.return_value = io.BytesIO(csv_content.encode("utf-8"))

    producer = MagicMock()
    processed_files = set()

    with pytest.raises(OSError):
        process_and_mark_complete(
            sftp,
            producer,
            directory,
            filename,
            DIRECTORIES[directory],
            processed_files,
        )

    file_id = f"{directory}/{filename}"

    assert file_id not in processed_files
    assert not cursor_path.exists()


def test_invalid_voice_row_is_rejected_and_not_published(
    tmp_path, monkeypatch
):
    reject_path = tmp_path / "rejected_rows.jsonl"
    monkeypatch.setattr(sftp_poller, "REJECT_FILE", str(reject_path))

    csv_content = (
        "msisdn,tower_id,call_type,dest_nr,call_duration_sec,start_time\n"
        "27821234567,T001,OUTGOING,27829876543,-30,"
        "2024-01-01T10:30:15.123456\n"
    )

    sftp = MagicMock()
    sftp.open.return_value = io.BytesIO(csv_content.encode("utf-8"))

    producer = MagicMock()
    producer.flush.return_value = 0

    process_file(
        sftp,
        producer,
        "/sftp/cdr_voice",
        "invalid_voice.csv",
        DIRECTORIES["/sftp/cdr_voice"],
    )

    producer.produce.assert_not_called()

    rejected = [
        json.loads(line)
        for line in reject_path.read_text(encoding="utf-8").splitlines()
    ]

    assert len(rejected) == 1
    assert rejected[0]["source_file"] == "invalid_voice.csv"
    assert rejected[0]["row_number"] == 1
    assert "call_duration_sec cannot be negative" in rejected[0]["reason"]



def test_invalid_timestamp_is_rejected_and_not_published(
    tmp_path, monkeypatch
):
    reject_path = tmp_path / "rejected_rows.jsonl"
    monkeypatch.setattr(sftp_poller, "REJECT_FILE", str(reject_path))

    csv_content = (
        "msisdn,tower_id,up_bytes,down_bytes,data_type,"
        "ip_address,website_url,event_datetime\n"
        "27821234567,T001,500,1000,4G,192.168.1.1,"
        "example.com,not-a-valid-timestamp\n"
    )

    sftp = MagicMock()
    sftp.open.return_value = io.BytesIO(csv_content.encode("utf-8"))

    producer = MagicMock()
    producer.flush.return_value = 0

    process_file(
        sftp,
        producer,
        "/sftp/cdr_data",
        "invalid_timestamp.csv",
        DIRECTORIES["/sftp/cdr_data"],
    )

    producer.produce.assert_not_called()

    rejected = [
        json.loads(line)
        for line in reject_path.read_text(encoding="utf-8").splitlines()
    ]

    assert len(rejected) == 1
    assert rejected[0]["source_file"] == "invalid_timestamp.csv"
    assert "event_datetime" in rejected[0]["reason"][0]
    assert "not a valid ISO datetime" in rejected[0]["reason"][0]


def test_normalize_timestamp_converts_to_utc():
    timestamp = "2024-01-01T12:30:15.123456+02:00"

    result = sftp_poller.normalize_timestamp(timestamp)

    assert result == "2024-01-01T10:30:15.123456+00:00"

def test_normalize_timestamp_assumes_utc_when_timezone_missing():
    timestamp = "2024-01-01T10:30:15.123456"

    result = sftp_poller.normalize_timestamp(timestamp)

    assert result == "2024-01-01T10:30:15.123456+00:00"


def test_reject_records_are_appended(tmp_path, monkeypatch):
    reject_path = tmp_path / "rejected_rows.jsonl"
    monkeypatch.setattr(sftp_poller, "REJECT_FILE", str(reject_path))

    sftp = MagicMock()
    producer = MagicMock()
    producer.flush.return_value = 0

    first_csv = (
        "msisdn,tower_id,up_bytes,down_bytes,data_type,"
        "ip_address,website_url,event_datetime\n"
        "invalid,T001,500,1000,4G,192.168.1.1,"
        "example.com,2024-01-01T10:30:15\n"
    )

    second_csv = (
        "msisdn,tower_id,up_bytes,down_bytes,data_type,"
        "ip_address,website_url,event_datetime\n"
        "invalid,T002,500,1000,4G,192.168.1.2,"
        "example.com,2024-01-01T11:30:15\n"
    )

    for filename, content in [
        ("first.csv", first_csv),
        ("second.csv", second_csv),
    ]:
        sftp.open.return_value = io.BytesIO(content.encode("utf-8"))

        process_file(
            sftp,
            producer,
            "/sftp/cdr_data",
            filename,
            DIRECTORIES["/sftp/cdr_data"],
        )

    rejected = [
        json.loads(line)
        for line in reject_path.read_text(encoding="utf-8").splitlines()
    ]

    assert len(rejected) == 2
    assert rejected[0]["source_file"] == "first.csv"
    assert rejected[1]["source_file"] == "second.csv"