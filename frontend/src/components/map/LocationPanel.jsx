/**
 * The selected location, and the way into the subsurface.
 *
 * This is the hinge of the whole flow and it did not exist: previously a click
 * only dropped a marker, and the only way to reach a 3D view was a "2D / 3D"
 * toggle in the header that carried neither the location nor the date.
 *
 * Coordinates are shown at the grid node, two decimals. The old panel printed
 * the raw click to six — 18.234567°N on a field whose cells are 0.25° apart,
 * which is four digits of precision the data does not have.
 */

import { useEffect, useState } from "react";
import { ArrowRight, Crosshair, MapPin } from "lucide-react";

export default function LocationPanel({
  point,
  domain,
  layer,
  value,
  isOcean,
  onSubmitCoords,
  onExplore,
}) {
  const [lat, setLat] = useState("");
  const [lon, setLon] = useState("");
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!point) return;
    setLat(point.lat.toFixed(2));
    setLon(point.lon.toFixed(2));
    setError(null);
  }, [point]);

  const submit = (event) => {
    event.preventDefault();
    // Stray spaces ("67 .500") are a typo, not a different number; strip them.
    // An empty box must not pass: Number("") is 0, a valid-looking coordinate.
    const clean = (v) => String(v).replace(/\s+/g, "");
    const latitude = clean(lat) === "" ? NaN : Number(clean(lat));
    const longitude = clean(lon) === "" ? NaN : Number(clean(lon));
    if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) {
      setError("Enter two numbers.");
      return;
    }
    if (
      latitude < domain.lat_min ||
      latitude > domain.lat_max ||
      longitude < domain.lon_min ||
      longitude > domain.lon_max
    ) {
      setError(
        `Outside the domain — ${domain.lat_min}–${domain.lat_max}°N, ${domain.lon_min}–${domain.lon_max}°E.`
      );
      return;
    }
    setError(null);
    onSubmitCoords(latitude, longitude);
  };

  return (
    <div className="hud-panel w-full max-md:p-2 p-3 max-md:bg-[#021124]/70 max-md:backdrop-blur-sm max-md:border-white/5" data-testid="location-panel">
      <div className="mb-2 flex items-center gap-2 max-md:hidden">
        <Crosshair className="h-3.5 w-3.5 text-cyan-300" />
        <span className="label-caps">Location</span>
      </div>

      {point ? (
        <div className="mb-3 max-md:mb-1.5 rounded-md border border-cyan-400/25 bg-cyan-400/5 max-md:px-2 px-3 max-md:py-1 py-2">
          <div className="font-mono max-md:text-xs text-sm text-cyan-100" data-testid="selected-coords">
            {point.lat.toFixed(2)}°N &nbsp;{point.lon.toFixed(2)}°E
          </div>
          <div className="mt-1 max-md:mt-0 font-mono max-md:text-[8px] text-[10px] text-slate-400">
            {isOcean === false ? (
              <span className="text-amber-300">Land — no water column here.</span>
            ) : value == null ? (
              <span className="text-slate-500">
                No {layer?.short ?? "value"} at this level — below the sea floor.
              </span>
            ) : (
              <>
                {layer?.short}: <span className="text-slate-200">{value.toFixed(2)} {layer?.unit}</span>
              </>
            )}
          </div>
        </div>
      ) : (
        <p className="max-md:hidden mb-3 flex items-start gap-2 text-[11px] leading-5 text-slate-400">
          <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
          Click anywhere on the ocean, or type a coordinate. Clicks snap to the nearest
          0.25° grid node.
        </p>
      )}

      <form onSubmit={submit} className="grid grid-cols-[1fr_1fr_auto] items-end max-md:gap-1 gap-2">
        <label className="min-w-0">
          <span className="max-md:hidden mb-1 block text-[9px] uppercase tracking-widest text-slate-500">Lat °N</span>
          <input
            aria-label="Latitude"
            inputMode="decimal"
            value={lat}
            onChange={(e) => setLat(e.target.value)}
            placeholder="15.00"
            className="w-full min-w-0 rounded border border-white/15 bg-white/5 max-md:px-1 px-2 max-md:py-1 py-1.5 font-mono text-xs text-white outline-none focus:border-cyan-400"
          />
        </label>
        <label className="min-w-0">
          <span className="max-md:hidden mb-1 block text-[9px] uppercase tracking-widest text-slate-500">Lon °E</span>
          <input
            aria-label="Longitude"
            inputMode="decimal"
            value={lon}
            onChange={(e) => setLon(e.target.value)}
            placeholder="88.00"
            className="w-full min-w-0 rounded border border-white/15 bg-white/5 max-md:px-1 px-2 max-md:py-1 py-1.5 font-mono text-xs text-white outline-none focus:border-cyan-400"
          />
        </label>
        <button
          type="submit"
          className="hud-btn rounded max-md:px-2 px-3 max-md:py-1 py-1.5 max-md:text-[10px] text-xs font-semibold"
        >
          Go
        </button>
      </form>

      {error && (
        <p role="alert" className="mt-2 text-[10px] text-rose-300">
          {error}
        </p>
      )}

      <button
        onClick={onExplore}
        disabled={!point || isOcean === false}
        data-testid="explore-subsurface"
        className="max-md:hidden mt-3 max-md:mt-1.5 flex w-full items-center justify-center gap-2 rounded-md border border-cyan-400/60 bg-cyan-400/15 px-3 max-md:py-1.5 py-2.5 max-md:text-[10px] text-xs font-bold uppercase tracking-widest text-cyan-100 transition hover:bg-cyan-400/25 disabled:cursor-not-allowed disabled:border-white/10 disabled:bg-white/5 disabled:text-slate-600"
      >
        Explore subsurface
        <ArrowRight className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}
