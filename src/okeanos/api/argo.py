"""Serving the gridded ARGO record that `scripts/build_argo_cube.py` froze.

The problem statement asks for a "validation framework using independent ARGO
observations" and names a gridded ARGO product as the in-situ dataset. This
module is what lets the viewer put a real observed profile beside the model's
own at a clicked point.

Three things it is careful about, because each is a way to show a number that
looks right and is not:

**These are not floats.** The product is INCOIS gridded ARGO - the in-situ
dataset SIH26066 names - a monthly variational analysis of ARGO profiles onto a
1 degree grid. There are no WMO numbers, cycles or trajectories in it. The API
says so in every response, and the viewer repeats it, because "ARGO float
measurement" and "monthly 1 degree gridded ARGO analysis" are different claims.
The product name is read from the cube itself, so an older Roemmich-Gilson cube
is labelled as what it is.

**Only where the floats decide.** A variational analysis fills every cell,
observed or not. The cube keeps a value only where the product's own relative
analysis error is at most 0.5 - the mask `okeanos.validate_argo` scores against
- so a clicked point in the Persian Gulf reports no coverage rather than
offering the analysis's first guess as a measurement.

**Monthly, against a daily model.** A date resolves to its calendar month. A
2022-07-15 reconstruction is compared against the July 2022 mean, not against
that day. Stated in the response.

**Coverage is real and patchy.** ARGO does not sample shallow shelf seas or the
northern Gulfs well, so plenty of ocean cells are NaN. That returns
`available: false` with a reason rather than the nearest cell that happens to
have data - silently substituting a different location is exactly the class of
error this project keeps writing down.

Nothing here computes skill. `reports/argo_validation.csv` holds the frozen
2020-21 measurement and `okeanos.score` refuses a second scoring of the test
split; this module only reports observations.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from okeanos.log import get

log = get("api.argo")

# Cubes built before the product name was stored inside them are all RG.
LEGACY_SOURCE = "Roemmich-Gilson gridded ARGO, 1° monthly optimal interpolation"

BUILD_HINT = "Build it with: python scripts/build_argo_cube.py"


class ArgoReader:
    """The gridded ARGO cube, held in RAM. About 20 MB for this domain."""

    def __init__(self, cube_path: Path | str) -> None:
        self.path = Path(cube_path)
        self.loaded = False
        self.months: list[str] = []
        self._temp: np.ndarray | None = None
        self._lat: np.ndarray | None = None
        self._lon: np.ndarray | None = None
        self._depths: np.ndarray | None = None
        self._index: dict[str, int] = {}
        self.source = LEGACY_SOURCE
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            log.warning(
                "No ARGO cube at %s, so the viewer will report ARGO as unavailable. %s",
                self.path, BUILD_HINT,
            )
            return
        try:
            with np.load(self.path) as z:
                keys = z["keys"].astype("datetime64[M]")
                self._temp = z["temp"]
                self._lat = z["lat"]
                self._lon = z["lon"]
                self._depths = z["depths"]
                if "source" in z.files:
                    self.source = str(z["source"])
        except Exception as exc:
            log.error("Failed to read the ARGO cube at %s: %s", self.path, exc)
            return

        self.months = [str(k) for k in keys]
        self._index = {m: i for i, m in enumerate(self.months)}
        self.loaded = True
        log.info(
            "ARGO cube: %d months %s..%s on a %dx%d grid",
            len(self.months), self.months[0], self.months[-1],
            len(self._lat), len(self._lon),
        )

    def coverage(self) -> dict:
        return {
            "source": self.source,
            "available": self.loaded,
            "months": self.months,
            "note": (
                "Monthly means on a 1° grid, not individual float profiles. "
                "A daily reconstruction is compared against its calendar month."
            ),
            "hint": None if self.loaded else BUILD_HINT,
        }

    def profile(self, date_str: str, lat: float, lon: float) -> dict:
        """The observed column at the grid cell containing (lat, lon), for that month."""
        month = date_str[:7]
        base = {
            "date": date_str,
            "month": month,
            "source": self.source,
            "requested": {"lat": lat, "lon": lon},
            "cell": None,
            "available": False,
            "profile": [],
            "reason": None,
        }

        if not self.loaded:
            base["reason"] = f"The gridded ARGO cube has not been built. {BUILD_HINT}"
            return base

        idx = self._index.get(month)
        if idx is None:
            base["reason"] = (
                f"No gridded ARGO for {month}. The record covers "
                f"{self.months[0]} to {self.months[-1]}."
            )
            return base

        i = int(np.abs(self._lat - lat).argmin())
        j = int(np.abs(self._lon - lon).argmin())
        cell_lat = float(self._lat[i])
        cell_lon = float(self._lon[j])
        base["cell"] = {"lat": cell_lat, "lon": cell_lon}

        column = self._temp[idx, :, i, j]
        if not np.isfinite(column).any():
            # Not an error. Floats genuinely do not sample shallow shelf seas,
            # and saying so beats snapping to a neighbour that does have data -
            # or serving the analysis's first guess as if it were measured.
            base["reason"] = (
                f"No gridded ARGO observation at {cell_lat:.1f}°N {cell_lon:.1f}°E — "
                "floats do not sample this cell well enough for the product to resolve "
                "it, as in most shallow shelf seas and marginal basins."
            )
            return base

        base["available"] = True
        base["profile"] = [
            {"depth_m": float(d), "temp_c": (float(v) if np.isfinite(v) else None)}
            for d, v in zip(self._depths, column, strict=False)
        ]
        return base
