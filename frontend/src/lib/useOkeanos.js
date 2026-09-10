/**
 * Data hooks over the Okeanos API, with a small in-memory cache.
 *
 * Scrubbing the timeline re-requests the same days constantly, so keeping the
 * recent ones makes the timeline scrub instead of stutter. Nothing here invents
 * data on failure: every hook returns `{ data, error, loading }` and the caller
 * has to render the error.
 *
 * Two caches, not one. A decoded surface field is 97 KB as Float32 and a volume
 * is 1.46 MB, so a single 48-entry cache holding both can retain 70 MB of
 * ArrayBuffers on a machine with 7.3 GB of RAM.
 */

import { useEffect, useRef, useState } from "react";
import {
  N_LAT,
  N_LON,
  fetchArgoCoverage,
  fetchArgoProfile,
  fetchField,
  fetchMetadata,
  fetchProfile,
  fetchReference,
  fetchReferenceProfile,
  fetchSlice,
  fetchValidation,
  fetchVolume,
} from "./okeanos";
import { fieldRange } from "./colormaps";
import { isMagnitude } from "./layers";

const fieldCache = new Map();
const volumeCache = new Map();
const FIELD_LIMIT = 48; // ~4.7 MB
const VOLUME_LIMIT = 8; // ~12 MB

function cached(store, limit, key, produce) {
  const hit = store.get(key);
  if (hit) return hit;
  const promise = produce().catch((err) => {
    store.delete(key); // never cache a failure; the API may just have been down
    throw err;
  });
  store.set(key, promise);
  if (store.size > limit) store.delete(store.keys().next().value);
  return promise;
}

export function useMetadata() {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  useEffect(() => {
    let alive = true;
    fetchMetadata()
      .then((data) => alive && setState({ data, error: null, loading: false }))
      .catch((error) => alive && setState({ data: null, error: error.message, loading: false }));
    return () => {
      alive = false;
    };
  }, []);
  return state;
}

/**
 * The rendered field for one layer, plus the vector components when it has any.
 *
 * `range` is the 2nd–98th percentile of the finite values, recomputed per field.
 * A fixed 0–32 °C scale — which is what the old legend claimed for everything —
 * renders every level below 300 m as a single flat blue, because the 1000 m
 * field only spans about 4.8–12 °C.
 */
export function useLayerField(layer, date, depthM) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const requestId = useRef(0);

  useEffect(() => {
    if (!layer || !date) return undefined;
    const id = ++requestId.current;
    setState((prev) => ({ ...prev, loading: true, error: null }));

    const key = layer.depthAware ? `${layer.id}|${date}|${depthM}` : `${layer.id}|${date}`;

    cached(fieldCache, FIELD_LIMIT, key, async () => {
      if (isMagnitude(layer)) {
        const [u, v] = await Promise.all(layer.components.map((c) => fetchField(date, c)));
        const speed = new Float32Array(u.length);
        for (let i = 0; i < u.length; i++) speed[i] = Math.hypot(u[i], v[i]);
        return { field: speed, u, v };
      }
      if (layer.kind === "model") return { field: await fetchSlice(date, depthM) };
      if (layer.kind === "reference") return { field: await fetchReference(date, depthM) };
      return { field: await fetchField(date, layer.variable) };
    })
      .then((payload) => {
        if (id !== requestId.current) return; // a later request already won
        setState({
          data: { ...payload, range: fieldRange(payload.field), nLat: N_LAT, nLon: N_LON },
          error: null,
          loading: false,
        });
      })
      .catch((error) => {
        if (id !== requestId.current) return;
        setState({ data: null, error: error.message, loading: false });
      });

    return undefined;
  }, [layer, date, depthM]);

  return state;
}

/**
 * The reconstructed column at the selected point, and the GLORYS column beside
 * it, as plain arrays aligned to `metadata.depths`.
 *
 * One request each of about a kilobyte. The previous version pulled the whole
 * 730 KB volume because the 3D view drew the entire basin at every level; the
 * subsurface view is one 0.25° cell, so the basin was 24,340 cells of waste.
 *
 * `null` in the array means the level is below the sea floor there. Kept as
 * null rather than dropped, so index k is always depth k.
 */
export function useColumn(date, lat, lon) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const requestId = useRef(0);

  useEffect(() => {
    if (!date || lat == null || lon == null) {
      setState({ data: null, error: null, loading: false });
      return undefined;
    }
    const id = ++requestId.current;
    setState((prev) => ({ ...prev, loading: true, error: null }));

    cached(fieldCache, FIELD_LIMIT, `column|${date}|${lat}|${lon}`, () =>
      fetchProfile(date, lat, lon)
    )
      .then((body) => {
        if (id !== requestId.current) return;
        setState({
          data: {
            isOcean: body.is_ocean,
            temps: body.profile.map((row) => row.temp_c),
            depths: body.profile.map((row) => row.depth_m),
          },
          error: null,
          loading: false,
        });
      })
      .catch((error) => {
        if (id !== requestId.current) return;
        setState({ data: null, error: error.message, loading: false });
      });

    return undefined;
  }, [date, lat, lon]);

  return state;
}

/** The GLORYS column at the same point. Fetched only when it is being shown. */
export function useGlorysColumn(date, lat, lon, enabled) {
  const [temps, setTemps] = useState(null);
  const requestId = useRef(0);

  useEffect(() => {
    if (!enabled || !date || lat == null || lon == null) {
      setTemps(null);
      return undefined;
    }
    const id = ++requestId.current;
    cached(fieldCache, FIELD_LIMIT, `glorys|${date}|${lat}|${lon}`, () =>
      fetchReferenceProfile(date, lat, lon)
    )
      .then((body) => {
        if (id === requestId.current) setTemps(body.profile.map((row) => row.temp_c));
      })
      .catch(() => {
        if (id === requestId.current) setTemps(null);
      });
    return undefined;
  }, [date, lat, lon, enabled]);

  return temps;
}

/**
 * All fifteen levels of the basin for a date, as views into one buffer.
 *
 * Its own cache, capped low: a volume is 1.46 MB decoded against 97 KB for a
 * surface field, so sharing one 48-entry cache with them could retain 70 MB.
 */
export function useVolume(date) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const requestId = useRef(0);

  useEffect(() => {
    if (!date) return undefined;
    const id = ++requestId.current;
    setState((prev) => ({ ...prev, loading: true, error: null }));

    cached(volumeCache, VOLUME_LIMIT, `volume|${date}`, () => fetchVolume(date))
      .then((flat) => {
        if (id !== requestId.current) return;
        const perLevel = N_LAT * N_LON;
        const levels = [];
        for (let k = 0; k < 15; k++) {
          levels.push(flat.subarray(k * perLevel, (k + 1) * perLevel));
        }
        setState({ data: { flat, levels }, error: null, loading: false });
      })
      .catch((error) => {
        if (id !== requestId.current) return;
        setState({ data: null, error: error.message, loading: false });
      });

    return undefined;
  }, [date]);

  return state;
}

/** Basin-wide ARGO skill by depth. Read once; it does not vary with the session. */
export function useValidation() {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  useEffect(() => {
    let alive = true;
    cached(fieldCache, FIELD_LIMIT, "validation", fetchValidation)
      .then((data) => alive && setState({ data, error: null, loading: false }))
      .catch((error) => alive && setState({ data: null, error: error.message, loading: false }));
    return () => {
      alive = false;
    };
  }, []);
  return state;
}

/**
 * The observed ARGO column at the selected point, for the date's month.
 *
 * `data.available === false` is a normal outcome, not an error: the record has
 * a start and an end, and ARGO does not resolve shallow shelf seas. `reason`
 * carries which, and the chart shows it rather than an empty series.
 */
export function useArgoProfile(date, lat, lon) {
  const [state, setState] = useState({ data: null, error: null, loading: false });
  const requestId = useRef(0);

  useEffect(() => {
    if (!date || lat == null || lon == null) {
      setState({ data: null, error: null, loading: false });
      return undefined;
    }
    const id = ++requestId.current;
    setState({ data: null, error: null, loading: true });

    cached(fieldCache, FIELD_LIMIT, `argo|${date.slice(0, 7)}|${lat}|${lon}`, () =>
      fetchArgoProfile(date, lat, lon)
    )
      .then((data) => {
        if (id !== requestId.current) return;
        setState({ data, error: null, loading: false });
      })
      .catch((error) => {
        if (id !== requestId.current) return;
        setState({ data: null, error: error.message, loading: false });
      });

    return undefined;
  }, [date, lat, lon]);

  return state;
}

/** Months the gridded ARGO record covers, for marking the timeline. */
export function useArgoCoverage() {
  const [months, setMonths] = useState(null);
  useEffect(() => {
    let alive = true;
    cached(fieldCache, FIELD_LIMIT, "argo-coverage", fetchArgoCoverage)
      .then((data) => alive && setMonths(data.available ? data.months : []))
      .catch(() => alive && setMonths([]));
    return () => {
      alive = false;
    };
  }, []);
  return months;
}
