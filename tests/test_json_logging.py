import io
import json

from shared.json_logging import configure_json_logging, get_json_logger


def test_json_logger_emits_parseable_record():
    stream = io.StringIO()
    configure_json_logging(stream=stream)
    logger = get_json_logger("test.shared_logger")

    logger.info("event completed", extra={"event": "test_event", "count": 3})

    record = json.loads(stream.getvalue())
    assert record["level"] == "INFO"
    assert record["logger"] == "test.shared_logger"
    assert record["message"] == "event completed"
    assert record["event"] == "test_event"
    assert record["count"] == 3
