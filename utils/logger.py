import logging
import sys
from logging import Logger


def configure_logging(level: str = "INFO") -> None:
    """Configure the root logger with a consistent formatter and stream handler."""
    root_logger = logging.getLogger()
    if root_logger.handlers:
        return

    root_logger.setLevel(level.upper())
    handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler.setFormatter(formatter)
    root_logger.addHandler(handler)


def get_logger(name: str) -> Logger:
    """Return a named logger configured for the application."""
    return logging.getLogger(name)
