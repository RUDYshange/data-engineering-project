import json

from common.logging_config import get_logger, JSONFormatter

def test_json_formatter_outputs_valid_json():

    import logging

    formatter = JSONFormatter()
    record = logging.LogRecord(
        name="cdr-poller",
        level=logging.INFO,
        pathname="test.py",
        lineno=1,
        msg="Poller started",
        args=(),
        exc_info=None
    )

    record.service = "cdr"

    result = json.loads(formatter.format(record))

    assert result["level"] == "INFO"
    assert result["service"] == "cdr"
    assert result["message"] == "Poller started"
    assert "timestamp" in result

def test_get_logger_returns_logger():

    logger = get_logger("cdr")

    assert logger.name == "cdr"
    assert logger.level == 20
