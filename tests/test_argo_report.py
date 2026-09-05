"""The ARGO validation must stay contemporaneous and must reach the reports.

Two failures are pinned here, both of which happened:

* `validate_argo.main()` collapsed both sides to a 12-month climatology while
  the base RG file covered 2004-2018 and the validation split was 2020-21. It
  raised nothing - it wrote figures into `reports/` showing day-of-year
  climatology beating the reanalysis, which is an artefact of the period
  mismatch. An empty month intersection must now be an error, not a fallback;
* the numbers we quoted came from a script that wrote no report, so
  `python -m okeanos.report` had no ARGO awareness at all and the only ARGO
  figures on disk were the artefact ones.
"""

from __future__ import annotations

import json

import numpy as np
import pytest

pytest.importorskip("gsw")
pytest.importorskip("torch")

from okeanos.grid import DEPTHS, N_DEPTH  # noqa: E402
from okeanos.validate_argo import match_months, to_year_months  # noqa: E402


def test_to_year_months_keeps_the_year():
    """A climatology collapse loses the year; this must not."""
    times = np.array(["2020-01-05", "2020-01-20", "2021-01-09"],
                     dtype="datetime64[D]")
    arr = np.ones((3, N_DEPTH, 2, 2), dtype="float32")
    arr[2] *= 5.0

    keys, out = to_year_months(arr, times)

    assert list(keys.astype(str)) == ["2020-01", "2021-01"], (
        "2020-01 and 2021-01 collapsed into one January - that is the bug "
        "that made the comparison uninterpretable")
    assert out[0].mean() == pytest.approx(1.0)
    assert out[1].mean() == pytest.approx(5.0)


def test_match_months_reports_an_empty_intersection():
    """Disjoint periods must yield nothing, so a caller cannot quietly average."""
    a_keys = np.array(["2004-01", "2004-02"], dtype="datetime64[M]")
    b_keys = np.array(["2020-01", "2020-02"], dtype="datetime64[M]")
    a = np.ones((2, N_DEPTH, 2, 2), dtype="float32")
    b = np.zeros((2, N_DEPTH, 2, 2), dtype="float32")

    common, ma, mb = match_months(a_keys, a, b_keys, b)

    assert len(common) == 0
    assert ma.shape[0] == 0 and mb.shape[0] == 0


def test_report_writes_argo_tables(tmp_path, monkeypatch):
    """okeanos.report must turn results/argo_*.npz into a citable page."""
    from okeanos import report as rep

    results = tmp_path / "results"
    reports = tmp_path / "reports"
    results.mkdir()
    reports.mkdir()
    monkeypatch.setattr(rep, "RESULTS", results)
    monkeypatch.setattr(rep, "REPORTS", reports)

    rng = np.random.default_rng(0)
    for label, stem in rep.ARGO_MODELS:
        np.savez(results / f"argo_{stem}.npz",
                 depths=DEPTHS,
                 rmse=rng.uniform(0.3, 2.0, N_DEPTH).astype("float32"),
                 bias=rng.uniform(-1, 1, N_DEPTH).astype("float32"),
                 corr=rng.uniform(0.7, 0.99, N_DEPTH).astype("float32"))
        (results / f"argo_{stem}.json").write_text(json.dumps({
            "label": label, "eval_split": "val", "matched_months": 24,
            "first_month": "2020-01", "last_month": "2021-12",
            "data_dir": "data/processed_b",
        }), encoding="utf-8")

    assert rep.write_argo_report() is True

    md = (reports / "argo_validation.md").read_text(encoding="utf-8")
    assert "24 matched months" in md
    # The retracted comparison has to stay named, so nobody reinstates it.
    assert "climatology against climatology" in md
    for label, _ in rep.ARGO_MODELS:
        assert label in md
    assert (reports / "argo_validation.png").exists()
    assert (reports / "argo_validation.csv").exists()

    # A home directory must never reach a committed artefact.
    assert "Users" not in md and "home/" not in md


def test_report_skips_argo_when_unscored(tmp_path, monkeypatch):
    """No ARGO results is a skip, not a crash - and not an empty table either."""
    from okeanos import report as rep

    monkeypatch.setattr(rep, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(rep, "REPORTS", tmp_path / "reports")
    (tmp_path / "results").mkdir()
    (tmp_path / "reports").mkdir()

    assert rep.write_argo_report() is False
    assert not (tmp_path / "reports" / "argo_validation.md").exists()
