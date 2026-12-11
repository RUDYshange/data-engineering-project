import csv
import json
import os
import time
import signal

from datetime import datetime, timezone

import paramiko
from confluent_kafka import Producer


SFTP_HOST = os.getenv("SFTP_HOST", "sftp")
SFTP_PORT = int(os.getenv("SFTP_PORT", "22"))
SFTP_USERNAME = os.getenv("SFTP_USERNAME", "cdr_data")
SFTP_PASSWORD = os.getenv("SFTP_PASSWORD")
CURSOR_FILE = os.getenv("CURSOR_FILE", "/var/lib/cdr-poller/cursor.json")
REJECT_FILE = os.getenv("REJECT_FILE", os.path.join(os.path.dirname(CURSOR_FILE), "rejected_rows.jsonl",),)



KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "redpanda-0:9092")

POLL_INTERVAL_SECONDS = int(os.getenv("POLL_INTERVAL_SECONDS", "10"))

DIRECTORIES = {
    "/sftp/cdr_data": {
        "topic": "cdr-data-events",
        "required_fields": {
            "msisdn",
            "tower_id",
            "up_bytes",
            "down_bytes",
            "data_type",
            "ip_address",
            "website_url",
            "event_datetime",
        },
    },
    "/sftp/cdr_voice": {
        "topic": "cdr-voice-events",
        "required_fields": {
            "msisdn",
            "tower_id",
            "call_type",
            "dest_nr",
            "call_duration_sec",
            "start_time",
        },
    },
}


from shared.json_logging import get_json_logger

logger = get_json_logger(__name__)

shutdown_requested = False

def handle_shutdown(signum, frame):

    global shutdown_requested
    shutdown_requested = True

def create_kafka_producer():

    return Producer({
        "bootstrap.servers": KAFKA_BOOTSTRAP_SERVERS,
        "acks": "all",
        "linger.ms": 100,
    })


def connect_sftp():

    if not SFTP_PASSWORD:
        raise ValueError("SFTP_PASSWORD environment variable is missing.")

    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    ssh.connect(
        hostname=SFTP_HOST,
        port=SFTP_PORT,
        username=SFTP_USERNAME,
        password=SFTP_PASSWORD,
        look_for_keys=False,
        allow_agent=False,
        timeout=10,
        banner_timeout=30,
        auth_timeout=15,
    )

    return ssh, ssh.open_sftp()


def decoded_lines(remote_file):

    for line in remote_file:
        if isinstance(line, bytes):
            yield line.decode("utf-8")

        else:
            yield line


def normalize_timestamp(value):
    """Parse a timestamp and return its UTC ISO representation."""
    if not value or not value.strip():
        raise ValueError("timestamp is missing")

    try:
        parsed = datetime.fromisoformat(
            value.strip().replace("Z", "+00:00")
        )
    except ValueError as error:
        raise ValueError("timestamp is not a valid ISO datetime") from error

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    else:
        parsed = parsed.astimezone(timezone.utc)

    return parsed.isoformat(timespec="microseconds")

def validate_row(row, directory):
    """Return a list of validation errors for a CDR row."""
    errors = []

    msisdn = (row.get("msisdn") or "").strip()
    if not msisdn.isdigit() or not 8 <= len(msisdn) <= 15:
        errors.append("msisdn must contain 8 to 15 digits")

    tower_id = (row.get("tower_id") or "").strip()
    if not tower_id:
        errors.append("tower_id is missing")

    if directory == "/sftp/cdr_data":
        numeric_fields = ("up_bytes", "down_bytes")
        timestamp_field = "event_datetime"
    elif directory == "/sftp/cdr_voice":
        numeric_fields = ("call_duration_sec",)
        timestamp_field = "start_time"
    else:
        errors.append(f"unsupported CDR directory: {directory}")
        return errors

    for field in numeric_fields:
        value = (row.get(field) or "").strip()

        try:
            number = int(value)
            if number < 0:
                errors.append(f"{field} cannot be negative")
        except ValueError:
            errors.append(f"{field} must be a non-negative integer")

    try:
        normalize_timestamp(row.get(timestamp_field) or "")
    except ValueError as error:
        errors.append(f"{timestamp_field}: {error}")

    return errors

def write_reject(filename, row_number, row, errors):
    """Persist one rejected row as a JSONL record."""
    reject = {
        "source_file": filename,
        "row_number": row_number,
        "reason": errors,
        "row": row,
    }

    reject_directory = os.path.dirname(REJECT_FILE)
    if reject_directory:
        os.makedirs(reject_directory, exist_ok=True)

    with open(REJECT_FILE, "a", encoding="utf-8") as reject_file:
        reject_file.write(json.dumps(reject) + "\n")
        reject_file.flush()
        os.fsync(reject_file.fileno())

    logger.warning(
        "Rejected CDR row",
        extra={
            "source_file": filename,
            "row_number": row_number,
            "reject_reason": errors,
        },
    )


def build_event(filename, row_number, row):

    event = dict(row)

    for timestamp_field in ("event_datetime", "start_time"):

        if timestamp_field in event:

            event[timestamp_field] = normalize_timestamp(event[timestamp_field])

    return {
        "event_id": f"{filename}:{row_number}",
        "source_file": filename,
        "row_number": row_number,
        "data": event,
    }



def process_file(sftp, producer, directory, filename, config):
    remote_path = f"{directory}/{filename}"
    topic = config["topic"]
    required_fields = config["required_fields"]

    logger.info("Processing file %s", remote_path)

    valid_count = 0
    rejected_count = 0

    with sftp.open(remote_path, "r") as remote_file:
        reader = csv.DictReader(decoded_lines(remote_file))

        if not reader.fieldnames:
            raise ValueError(f"CSV has no header: {remote_path}")

        missing_fields = required_fields - set(reader.fieldnames)

        if missing_fields:
            raise ValueError(
                f"{filename} is missing columns: {sorted(missing_fields)}"
            )

        for row_number, row in enumerate(reader, start=1):
            errors = validate_row(row, directory)

            if errors:
                write_reject(filename, row_number, row, errors)
                rejected_count += 1
                continue

            event = build_event(filename, row_number, row)

            producer.produce(
                topic=topic,
                key=row["msisdn"].strip().encode("utf-8"),
                value=json.dumps(event).encode("utf-8"),
            )

            producer.poll(0)
            valid_count += 1

    remaining = producer.flush(30)

    if remaining:
        raise RuntimeError(
            f"{remaining} Kafka messages were not delivered for {filename}"
        )

    logger.info(
        "Finished processing file %s",
        filename,
        extra={
            "topic": topic,
            "published_rows": valid_count,
            "rejected_rows": rejected_count,
        },
    )

def poll_sftp():

    global shutdown_requested
    shutdown_requested = False

    signal.signal(signal.SIGTERM, handle_shutdown)
    signal.signal(signal.SIGINT, handle_shutdown)

    producer = create_kafka_producer()
    processed_files = load_cursor()

    logger.info("CDR SFTP poller started")

    while not shutdown_requested:

        ssh = None
        sftp = None

        try:
            ssh, sftp = connect_sftp()

            for directory, config in DIRECTORIES.items():

                if shutdown_requested:
                    break

                filenames = sorted(sftp.listdir(directory))

                for filename in filenames:

                    if shutdown_requested:
                        break

                    if not filename.endswith(".csv"):
                        continue

                    process_and_mark_complete(
                        sftp,
                        producer,
                        directory,
                        filename,
                        config,
                        processed_files,
                    )

            if not shutdown_requested:
                time.sleep(POLL_INTERVAL_SECONDS)

        except Exception:
            logger.exception("SFTP polling cycle failed")

            if not shutdown_requested:
                time.sleep(POLL_INTERVAL_SECONDS)

        finally:
            if sftp:
                sftp.close()

            if ssh:
                ssh.close()

    logger.info("Shutdown requested. Flushing remaining Kafka messages.")

    remaining = producer.flush(30)

    if remaining:
        logger.warning(
            "%s Kafka messages remain undelivered during shutdown",
            remaining,
        )

    logger.info("CDR SFTP poller stopped cleanly")

def load_cursor():

    if not os.path.exists(CURSOR_FILE):
        logger.info("No existing cursor found. Starting with an empty cursor.")
        return set()

    try:
        with open(CURSOR_FILE, "r", encoding="utf-8") as cursor_file:
            cursor_data = json.load(cursor_file)

            completed_files = set(cursor_data.get("completed_files", []))
            logger.info("Loaded %s completed files from cursor", len(completed_files))

            return completed_files

    except (json.JSONDecodeError, OSError, AttributeError) as error:
        logger.warning("Could not read cursor file: %s. Starting with an empty cursor.", error)
        return set()


def save_cursor(completed_files):

    cursor_directory = os.path.dirname(CURSOR_FILE)
    os.makedirs(cursor_directory, exist_ok=True)

    temporary_file = f"{CURSOR_FILE}.tmp"

    cursor_data = {"completed_files": sorted(completed_files)}

    with open(temporary_file, "w", encoding="utf-8") as cursor_file:

        json.dump(cursor_data, cursor_file, indent=4)
        cursor_file.flush()
        os.fsync(cursor_file.fileno())

    os.replace(temporary_file, CURSOR_FILE)

    logger.info("Saved cursor with %s completed files", len(completed_files))


def process_and_mark_complete(sftp, producer, directory, filename, config, processed_files):

    file_id = f"{directory}/{filename}"

    if file_id in processed_files:
        logger.info("Skipping previously completed file %s", file_id)

        return False

    process_file(sftp, producer, directory, filename, config)

    processed_files.add(file_id)
    save_cursor(processed_files)

    return True




if __name__ == "__main__":

    poll_sftp()
