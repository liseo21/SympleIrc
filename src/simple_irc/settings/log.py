"""The connection log (connection.log in the SimpleIRC folder). It records every
connection attempt, error and disconnect, so problems can be looked into later.

Any part of the program writes to it with Python's logging module:
    logger = logging.getLogger(__name__)
    logger.info("something happened")
Nothing is written until setup_logging has been called, which main does at start."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from simple_irc.settings.paths import data_folder

LOG_FILE = "connection.log"
MAX_BYTES = 200_000  # when the log is bigger than this, it becomes connection.log.1 and a new one starts

_handler: logging.Handler | None = None


def setup_logging(folder: Path | None = None) -> Path | None:
    """Send the program's log lines to connection.log. Returns where it is, or
    None if the folder could not be made (the program carries on without a log)."""
    global _handler
    logger = logging.getLogger("simple_irc")
    if _handler is not None:
        logger.removeHandler(_handler)
        _handler.close()
        _handler = None
    folder = folder or data_folder()
    path = folder / LOG_FILE
    try:
        folder.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(path, maxBytes=MAX_BYTES, backupCount=1, encoding="utf-8")
    except OSError:
        return None
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    _handler = handler
    return path
