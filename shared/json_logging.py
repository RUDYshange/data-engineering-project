import logging
import sys

from pythonjsonlogger.json import JsonFormatter


def configure_json_logging(
    level: int | str = logging.INFO,
    stream=sys.stdout,
) -> None:
    """Configure the root logger with machine-readable JSON records."""
    root_logger = logging.getLogger()

    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)
        handler.close()

    handler = logging.StreamHandler(stream)
    handler.setFormatter(
        JsonFormatter(
            "%(asctime)s %(levelname)s %(name)s %(message)s",
            rename_fields={
                "asctime": "timestamp",
                "levelname": "level",
                "name": "logger",
            },
        )
    )

    root_logger.addHandler(handler)
    root_logger.setLevel(level)


def get_json_logger(name: str) -> logging.Logger:
    """Return a named logger after ensuring JSON logging is configured."""
    if not logging.getLogger().handlers:
        configure_json_logging()
    return logging.getLogger(name)
