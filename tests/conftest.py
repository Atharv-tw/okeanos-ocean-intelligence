"""Test-session setup.

Keeps test output out of logs/okeanos.log. Without this, a test run writes
"2011 built ..." lines into the same file a live multi-day ingest is writing to,
which makes the run log untrustworthy exactly when you need it to diagnose a
failure.
"""

import logging

import pytest

from okeanos import log as okeanos_log


@pytest.fixture(scope="session", autouse=True)
def _quiet_logging():
    """Configure okeanos logging to console only, at WARNING."""
    okeanos_log.setup(to_file=False, level=logging.WARNING)
    logger = logging.getLogger("okeanos")
    for handler in list(logger.handlers):
        if isinstance(handler, logging.FileHandler):
            logger.removeHandler(handler)
            handler.close()
    logger.setLevel(logging.WARNING)
    yield
