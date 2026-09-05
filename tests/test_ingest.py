"""Per-year process isolation.

A single long-lived ingest process grew to ~5.9 GB committed over four years on
a 7.3 GB machine, drove free memory to 0.2 GB and thrashed. The allocations are
inside the download toolbox, so the reliable fix is to end the process with the
year. These tests pin the plumbing, since a silently-broken --isolate would
reintroduce the leak without any visible failure.
"""

import sys

import pytest

from okeanos.data import ingest


@pytest.fixture
def captured(monkeypatch):
    calls = []

    class Result:
        returncode = 0

    monkeypatch.setattr(ingest.subprocess, "run",
                        lambda cmd, **kw: calls.append(cmd) or Result())
    monkeypatch.setattr(ingest, "processed_ok", lambda y: True)
    return calls


def test_isolated_worker_runs_one_year_in_a_child(captured):
    assert ingest.ingest_year_isolated(2015) is True
    assert len(captured) == 1
    cmd = captured[0]
    assert cmd[0] == sys.executable
    assert "okeanos.data.ingest" in cmd
    assert "--year-list" in cmd and "2015" in cmd


def test_child_does_not_recurse(captured):
    """The child must run the in-process path or it would spawn forever."""
    ingest.ingest_year_isolated(2015)
    assert "--no-isolate" in captured[0]


def test_flags_are_forwarded_to_the_child(captured):
    ingest.ingest_year_isolated(2015, keep_raw=True, overwrite=True)
    assert "--keep-raw" in captured[0]
    assert "--overwrite" in captured[0]


def test_flags_absent_when_not_requested(captured):
    ingest.ingest_year_isolated(2015)
    assert "--keep-raw" not in captured[0]
    assert "--overwrite" not in captured[0]


def test_success_is_judged_by_output_not_exit_code(monkeypatch):
    """A worker can exit non-zero after the arrays landed, and vice versa."""
    class Bad:
        returncode = 1

    monkeypatch.setattr(ingest.subprocess, "run", lambda cmd, **kw: Bad())
    monkeypatch.setattr(ingest, "processed_ok", lambda y: True)
    assert ingest.ingest_year_isolated(2015) is True

    monkeypatch.setattr(ingest, "processed_ok", lambda y: False)
    assert ingest.ingest_year_isolated(2015) is False
