"""The ARGO validation must stay contemporaneous and must reach the reports.

Two failures are pinned here, both of which happened:

* `validate_argo.main()` collapsed both sides to a 12-month climatology while
  the base RG file covered 2004-2018 and the validation split was 2020-21. It
  raised nothing - it wrote figures into `reports/` showing day-of-year
  climatology beating the reanalysis, which is an artefact of the period
  mismatch. An empty month intersection must now be an error, not a fallback;
* the numbers we quoted came from a script that wrote no report, so
  `python -m okeanos.report` had no ARGO awareness at all and the only ARGO
  figures on disk were the artefact ones;
* the climatology row was fitted on every fourth day of each year - the same 92
  days-of-year every year - and scored 0.965 against Roemmich-Gilson where the
  real floor scores 0.730. The network's quoted 19% margin over climatology
  against floats was that bug.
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


def _write_scored(results, source, rng, *, unet_better_than_floor=False):
    """Result files as validate_argo writes them for one ARGO source."""
    from okeanos import report as rep

    base = {"glorys": 0.90, "climatology": 0.82, "unet": 0.85}
    if unet_better_than_floor:
        base["unet"] = 0.70
    for label, stem in rep.ARGO_MODELS:
        rmse = np.full(N_DEPTH, base[stem], dtype="float32")
        rmse[0] = np.nan                         # no observation at 0 m
        name = f"argo_{source}_{stem}"
        np.savez(results / f"{name}.npz", depths=DEPTHS, rmse=rmse,
                 bias=rng.uniform(-1, 1, N_DEPTH).astype("float32"),
                 corr=rng.uniform(0.7, 0.99, N_DEPTH).astype("float32"))
        meta = {"label": label, "argo_source": source, "eval_split": "val",
                "matched_months": 24, "first_month": "2020-01", "last_month": "2021-12",
                "data_dir": "data/processed_b", "scoring_event": "abc123",
                "argo_description": f"{source} description",
                "rmse_mean_sub": base[stem], "corr_mean_sub": 0.9,
                "rmse_thermocline": base[stem] + 0.3, "corr_thermocline": 0.8}
        if source == "incois":
            meta["cleaning"] = {"undeclared_fill": 1596, "non_physical": 56,
                                "unsupported": 604264, "max_rel_error": 0.5,
                                "physical_range": [-2.5, 36.0]}
            meta["sensitivity"] = {
                "rel_error<=0.3": {
                    "GLORYS (target)": {"rmse_mean_sub": 0.75, "rmse_thermocline": 1.16},
                    "Climatology (floor)": {"rmse_mean_sub": 0.75, "rmse_thermocline": 1.12},
                    "U-Net (Stage B)": {"rmse_mean_sub": 0.74, "rmse_thermocline": 1.11,
                                        "spread": {"rmse_mean_sub": 0.01,
                                                   "rmse_thermocline": 0.02}}},
            }
        if stem == "unet":
            meta["seeds"] = [{"seed": s, "checkpoint_sha": f"sha{s}",
                              "rmse_mean_sub": base[stem], "rmse_thermocline": 1.2}
                             for s in (42, 43, 44)]
            meta["spread"] = {"rmse_mean_sub": 0.016, "corr_mean_sub": 0.003,
                              "rmse_thermocline": 0.038, "corr_thermocline": 0.007}
        (results / f"{name}.json").write_text(json.dumps(meta), encoding="utf-8")


@pytest.fixture
def argo_dirs(tmp_path, monkeypatch):
    from okeanos import report as rep

    results, reports = tmp_path / "results", tmp_path / "reports"
    results.mkdir()
    reports.mkdir()
    monkeypatch.setattr(rep, "RESULTS", results)
    monkeypatch.setattr(rep, "REPORTS", reports)
    return results, reports


def test_report_leads_with_incois_and_cross_checks_rg(argo_dirs):
    """okeanos.report must turn results/argo_<source>_*.npz into a citable page."""
    from okeanos import report as rep

    results, reports = argo_dirs
    rng = np.random.default_rng(0)
    _write_scored(results, "incois", rng)
    _write_scored(results, "rg", rng)

    assert rep.write_argo_report() is True
    md = (reports / "argo_validation.md").read_text(encoding="utf-8")

    assert "**Reference: incois description.**" in md
    assert "24 matched months" in md
    # The retracted comparison has to stay named, so nobody reinstates it.
    assert "climatology against climatology" in md
    assert "3 seeds" in md and "0.850 ± 0.016" in md
    assert "Cross-check against Roemmich-Gilson" in md
    assert "the two products agree" in md
    assert "Does it depend on where INCOIS is trusted?" in md
    assert "The ordering changes with the mask" in md
    # The floor finding and the correction record are both computed onto the page.
    assert "Climatology is the closest row" in md
    assert "this row was broken" in md
    assert "| 42 | `sha42` |" in md

    for f in ("argo_validation.png", "argo_validation.csv",
              "argo_validation_rg.csv", "argo_validation_rg.png"):
        assert (reports / f).exists(), f
    # A home directory must never reach a committed artefact.
    assert "Users" not in md and "home/" not in md


def test_the_csv_column_contract_holds(argo_dirs):
    """The API's /validation and okeanos.variance read these names from the headline."""
    from okeanos import report as rep

    results, reports = argo_dirs
    _write_scored(results, "incois", np.random.default_rng(1))
    rep.write_argo_report()
    header = (reports / "argo_validation.csv").read_text(encoding="utf-8").split("\n")[0]
    for col in ("depth_m", "GLORYS (target)_rmse", "U-Net (Stage B)_rmse",
                "U-Net (Stage B)_bias", "U-Net (Stage B)_corr"):
        assert col in header.split(","), col


def test_floor_section_does_not_claim_what_the_numbers_do_not_say(argo_dirs):
    from okeanos import report as rep

    results, reports = argo_dirs
    _write_scored(results, "incois", np.random.default_rng(2), unet_better_than_floor=True)
    rep.write_argo_report()
    md = (reports / "argo_validation.md").read_text(encoding="utf-8")
    assert "Climatology is the closest row" not in md
    assert "this row was broken" in md       # the correction record stays regardless


def test_report_says_so_when_incois_is_missing(argo_dirs):
    from okeanos import report as rep

    results, reports = argo_dirs
    _write_scored(results, "rg", np.random.default_rng(3))
    assert rep.write_argo_report() is True
    md = (reports / "argo_validation.md").read_text(encoding="utf-8")
    assert "INCOIS has not been scored" in md


def test_unsourced_legacy_files_are_never_read(argo_dirs):
    """`argo_<stem>.npz` predates the source split; mixing it in is the clobber bug."""
    from okeanos import report as rep

    results, reports = argo_dirs
    for _, stem in rep.ARGO_MODELS:
        np.savez(results / f"argo_{stem}.npz", depths=DEPTHS,
                 rmse=np.ones(N_DEPTH), bias=np.zeros(N_DEPTH), corr=np.ones(N_DEPTH))
    assert rep.write_argo_report() is False
    assert not (reports / "argo_validation.md").exists()


# --- the orientation check -------------------------------------------------

def _target(n_months=12, n_lat=20, n_lon=30):
    """A field with a meridional gradient, a zonal one and a seasonal cycle."""
    m, la, lo = np.meshgrid(np.arange(n_months), np.arange(n_lat), np.arange(n_lon),
                            indexing="ij")
    surf = 30.0 - 0.3 * la + 0.05 * lo + 1.5 * np.sin(2 * np.pi * m / 12)
    return np.repeat(surf[:, None], N_DEPTH, axis=1).astype("float32")


def test_orientation_check_passes_a_correct_read():
    from okeanos.validate_argo import check_against_target

    t = _target()
    obs = t + np.random.default_rng(0).normal(0, 0.3, t.shape).astype("float32")
    rs = check_against_target(t, obs, None)
    assert rs["as read"] == max(rs.values())


@pytest.mark.parametrize("misread", [
    lambda o: o[:, :, ::-1, :],            # latitude reversed
    lambda o: o[:, :, :, ::-1],            # longitude reversed
    lambda o: np.roll(o, 1, axis=0),       # a month out
])
def test_orientation_check_catches_a_misread(misread):
    """A misread keeps plausible values in an array of the right shape."""
    from okeanos.validate_argo import check_against_target

    t = _target()
    with pytest.raises(RuntimeError):
        check_against_target(t, misread(t.copy()), None)


def test_orientation_check_refuses_a_reference_that_barely_agrees():
    """The r = 0.58 case: correctly aligned, but mostly first guess."""
    from okeanos.validate_argo import check_against_target

    t = _target()
    rng = np.random.default_rng(1)
    obs = t + rng.normal(0, 4.0, t.shape).astype("float32")
    with pytest.raises(RuntimeError, match="below 0.8"):
        check_against_target(t, obs, None)


# --- seeds and the floor ---------------------------------------------------

def test_seed_summary_is_the_mean_of_the_seeds_with_their_spread():
    from okeanos.validate_argo import seed_summary

    def res(v):
        return {"depths": DEPTHS, "rmse": np.full(N_DEPTH, v), "bias": np.zeros(N_DEPTH),
                "corr": np.ones(N_DEPTH), "rmse_mean": v, "corr_mean": 1.0,
                "rmse_mean_sub": v, "corr_mean_sub": 1.0,
                "rmse_thermocline": v + 1, "corr_thermocline": 1.0}

    s = seed_summary([{"seed": k, "sha": str(k), "res": res(v)}
                      for k, v in ((42, 0.8), (43, 0.9), (44, 1.0))])
    assert s["rmse_mean_sub"] == pytest.approx(0.9)
    assert s["spread"]["rmse_mean_sub"] == pytest.approx(0.1)      # ddof=1
    np.testing.assert_allclose(s["rmse"], 0.9)
    assert [x["seed"] for x in s["seeds"]] == [42, 43, 44]


def test_the_argo_floor_is_the_ladder_floor(tmp_path):
    """validate_argo's climatology must be the same model as baselines.climatology.

    It used to fit on `Y[::4]` per year - the same 92 days-of-year every year -
    and scored 0.965 against Roemmich-Gilson where the real floor scores 0.730.
    """
    from okeanos.anomaly import fit_climatology
    from okeanos.baselines.climatology import fit

    rng = np.random.default_rng(0)
    Ys, ts = [], []
    for y in (2011, 2012):                         # one 365-day, one leap year
        t = np.arange(f"{y}-01-01", f"{y + 1}-01-01", dtype="datetime64[D]")
        Y = rng.normal(20, 2, (len(t), N_DEPTH, 2, 3)).astype("float32")
        np.save(tmp_path / f"Y_{y}.npy", Y)
        np.save(tmp_path / f"t_{y}.npy", t)
        Ys.append(Y)
        ts.append(t)

    ours = fit_climatology(tmp_path, [2011, 2012], window=0)
    ladder = fit(np.concatenate(Ys), np.concatenate(ts))
    np.testing.assert_allclose(ours[1:367], ladder[1:367], rtol=0, atol=1e-5)


def test_report_skips_argo_when_unscored(tmp_path, monkeypatch):
    """No ARGO results is a skip, not a crash - and not an empty table either."""
    from okeanos import report as rep

    monkeypatch.setattr(rep, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(rep, "REPORTS", tmp_path / "reports")
    (tmp_path / "results").mkdir()
    (tmp_path / "reports").mkdir()

    assert rep.write_argo_report() is False
    assert not (tmp_path / "reports" / "argo_validation.md").exists()
