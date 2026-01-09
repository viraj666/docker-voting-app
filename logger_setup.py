import logging
import sys
from logging.handlers import RotatingFileHandler
import os

def create_logger():
    """
    Create and configure a logger that writes logs to:
    1. /logs/voting.log (INFO and above, UTF-8, rotated)
    2. /logs/errors.log (ERROR and CRITICAL only, UTF-8, rotated)
    3. Console (DEBUG and above, safe plain text)
    """

    # Ensure /logs directory exists
    log_dir = os.path.join(os.getcwd(), "logs")
    os.makedirs(log_dir, exist_ok=True)

    # Create a logger object with a custom name
    logger = logging.getLogger("VotingAppLogger")
    logger.setLevel(logging.DEBUG)  # Capture everything

    # ===== File Handler: General Logs =====
    file_handler = RotatingFileHandler(
        os.path.join(log_dir, "voting.log"),
        maxBytes=1_000_000,
        backupCount=5,
        encoding="utf-8"
    )
    file_handler.setLevel(logging.INFO)

    # ===== File Handler: Error Logs =====
    error_handler = RotatingFileHandler(
        os.path.join(log_dir, "errors.log"),
        maxBytes=1_000_000,
        backupCount=5,
        encoding="utf-8"
    )
    error_handler.setLevel(logging.ERROR)

    # ===== Console Handler =====
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG)

    # ===== Formatter =====
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        "%Y-%m-%d %H:%M:%S"
    )
    file_handler.setFormatter(formatter)
    error_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)

    # ===== Attach Handlers =====
    logger.addHandler(file_handler)
    logger.addHandler(error_handler)
    logger.addHandler(console_handler)

    return logger

# ===== Standalone Test =====
if __name__ == "__main__":
    log = create_logger()
    log.debug("DEBUG message (for tracing).")
    log.info("INFO message (normal events).")
    log.warning("WARNING message (something might be wrong).")
    log.error("ERROR message (an operation failed).")
    log.critical("CRITICAL message (serious failure).")
