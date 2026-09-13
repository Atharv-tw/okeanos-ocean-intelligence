import { DataUtils } from 'three';

/* Both env names, and in the same order as `lib/okeanos.js` resolves them.
 * This module read only REACT_APP_BACKEND_URL and that one read only
 * REACT_APP_API_URL, so with one of the two set the map and the 3D view
 * pointed at different hosts. */
const ROOT_BASE = (
  process.env.REACT_APP_API_URL ||
  process.env.REACT_APP_BACKEND_URL ||
  "https://65.1.95.49.nip.io"
).replace(/\/$/, "");

const GRID_NX = 241;
const GRID_NY = 101;
const DEPTH_LEVELS = [0, 5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 300, 500, 700, 1000];

let CACHED_TIMESTEPS = null;

function getDateString(day) {
  if (typeof day === 'string') return day;
  if (CACHED_TIMESTEPS && CACHED_TIMESTEPS.length > day) {
    return CACHED_TIMESTEPS[day];
  }
  return `2022-06-${String((day || 0) + 1).padStart(2, '0')}`;
}

async function fetchFloat16BinaryAs2D(url, nx, ny) {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`Failed to fetch binary data from ${url} - Status ${response.status}`);
  }
  
  // Inspect headers safely (they might not be exposed by CORS if not configured properly, but we attempt)
  const shapeStr = response.headers.get("x-shape");
  if (shapeStr && shapeStr !== `${ny},${nx}`) {
     console.warn(`Shape mismatch warning: Expected ${ny},${nx} but got ${shapeStr}`);
  }

  const buffer = await response.arrayBuffer();
  
  // Validate payload byte length
  const expectedBytes = nx * ny * 2;
  if (buffer.byteLength !== expectedBytes) {
    throw new Error(`Invalid payload length for ${nx}x${ny}. Expected ${expectedBytes} but got ${buffer.byteLength}`);
  }

  const uint16 = new Uint16Array(buffer);
  const data = [];
  let min = Infinity;
  let max = -Infinity;

  for (let j = 0; j < ny; j++) {
    const row = [];
    for (let i = 0; i < nx; i++) {
      const val = DataUtils.fromHalfFloat(uint16[j * nx + i]);
      row.push(val);
      if (!isNaN(val)) {
        if (val < min) min = val;
        if (val > max) max = val;
      }
    }
    data.push(row);
  }
  
  // If array is all NaN
  if (min === Infinity) {
    min = 0;
    max = 0;
  }

  return { data, min, max };
}

async function fetchJson(url) {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`Failed to fetch JSON from ${url} - Status ${response.status}`);
  }
  return response.json();
}

export async function fetchMeta() {
  try {
    const meta = await fetchJson(`${ROOT_BASE}/metadata`);

    // The same two refusals the map's client makes, for the same reasons. This
    // view had neither, so it would have drawn an untrained network's
    // activations, or a Stage A reconstruction, as an ocean.
    if (!meta.model_loaded) {
      throw new Error(
        "The API has no trained checkpoint loaded, so every temperature it returns " +
        "would be an untrained network's activations. Not displaying them."
      );
    }
    if (meta.stage !== "B") {
      throw new Error(
        `The API is serving Stage ${meta.stage} (${meta.in_channels} input channels). ` +
        "Stage A inputs come from the target's own ocean model, which makes the " +
        "reconstruction circular. Only Stage B satellite inputs are displayed."
      );
    }

    let timesteps = [];
    if (meta.splits && meta.splits.test) {
      const start = new Date(meta.splits.test[0]);
      const end = new Date(meta.splits.test[1]);
      let curr = new Date(start);
      while (curr <= end) {
        timesteps.push(curr.toISOString().split('T')[0]);
        curr.setDate(curr.getDate() + 1);
      }
    } else {
      timesteps = Array.from({length: 30}, (_, i) => `2022-06-${String(i+1).padStart(2, '0')}`);
    }
    
    CACHED_TIMESTEPS = timesteps;
    
    return {
      grid: {
        lat_min: meta.domain?.lat_min || 5.0,
        lat_max: meta.domain?.lat_max || 30.0,
        lon_min: meta.domain?.lon_min || 45.0,
        lon_max: meta.domain?.lon_max || 105.0,
        nx: meta.grid_shape?.[1] || GRID_NX,
        ny: meta.grid_shape?.[0] || GRID_NY,
        depth_levels: meta.depths || DEPTH_LEVELS
      },
      datasets: ["ai_reconstruction", "glorys_reference", "satellite_input"],
      surface_vars: meta.input_vars || ["sst", "sss", "sla", "ucur", "vcur", "uwnd", "vwnd"],
      regions: [{ id: "full", name: "North Indian Ocean", lat: [5, 30], lon: [45, 105] }],
      timesteps: timesteps,
      num_steps: timesteps.length,
      stage: meta.stage,
      fingerprint: meta.checkpoint_fingerprint
    };
  } catch (err) {
    // No fallback. The mock this used to fall back to returned plausible
    // fields, so a dead backend looked identical to a working one. Surface it.
    console.error("GET /metadata failed - the API is unreachable.", err);
    throw err;
  }
}

export async function fetchSlice({ depth, day, dataset = "ai" }) {
  const dateStr = getDateString(day);
  const endpoint = dataset === "glorys_reference" ? `/reference/${dateStr}/${depth}` : `/slice/${dateStr}/${depth}`;
  const url = `${ROOT_BASE}${endpoint}`;
  
  const result = await fetchFloat16BinaryAs2D(url, GRID_NX, GRID_NY);
  
  return { 
    depth, 
    day: dateStr, 
    dataset, 
    nx: GRID_NX, 
    ny: GRID_NY, 
    data: result.data, 
    min: result.min, 
    max: result.max 
  };
}

/**
 * Fifteen depth levels for a date, for whichever dataset the toggle names.
 *
 * Two of the three used to show something other than their label:
 *
 * - **GLORYS Reference** requested `/reference/{date}/0` - one 0 m slice - and
 *   then copied that slice into all fifteen levels ("if it's a single slice,
 *   just reuse offset 0"). The reanalysis appeared as a column of constant
 *   temperature from the surface to 1000 m: no thermocline, in a viewer whose
 *   subject is the thermocline. It now fetches each level.
 * - **Satellite Input** fell through to `/volume/{date}`, the model's own
 *   reconstruction, because the endpoint was chosen by "is it GLORYS?". The
 *   inputs are surface fields and have no subsurface; there is nothing to
 *   stack, so this returns null and the scene draws the surface alone.
 */
export async function fetchVolume({ day, dataset = "ai_reconstruction" }) {
  const dateStr = getDateString(day);
  const nz = DEPTH_LEVELS.length;

  if (dataset === "satellite_input") return null;

  if (dataset === "glorys_reference") {
    const levels = await Promise.all(
      DEPTH_LEVELS.map((depth) =>
        fetchFloat16BinaryAs2D(`${ROOT_BASE}/reference/${dateStr}/${depth}`, GRID_NX, GRID_NY)
      )
    );
    return {
      day: dateStr,
      dataset,
      nx: GRID_NX,
      ny: GRID_NY,
      nz,
      slices: levels.map((level, d) => ({ depth: DEPTH_LEVELS[d], data: level.data })),
    };
  }

  const url = `${ROOT_BASE}/volume/${dateStr}`;
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Failed to fetch volume from ${url}`);

  const buffer = await response.arrayBuffer();
  const expectedBytes = nz * GRID_NX * GRID_NY * 2;
  if (buffer.byteLength !== expectedBytes) {
    throw new Error(`Invalid volume payload length. Expected ${expectedBytes} but got ${buffer.byteLength}`);
  }

  const uint16 = new Uint16Array(buffer);
  const slices = [];
  const pointsPerSlice = GRID_NX * GRID_NY;

  for (let d = 0; d < nz; d++) {
    const data = [];
    const offset = d * pointsPerSlice;
    for (let j = 0; j < GRID_NY; j++) {
      const row = [];
      for (let i = 0; i < GRID_NX; i++) {
        row.push(DataUtils.fromHalfFloat(uint16[offset + (j * GRID_NX + i)]));
      }
      data.push(row);
    }
    slices.push({ depth: DEPTH_LEVELS[d], data });
  }

  return { day: dateStr, dataset, nx: GRID_NX, ny: GRID_NY, nz, slices };
}

export async function fetchSurface({ variable, day }) {
  const dateStr = getDateString(day);
  const url = `${ROOT_BASE}/field/${dateStr}/${variable}`;
  const result = await fetchFloat16BinaryAs2D(url, GRID_NX, GRID_NY);
  return { var: variable, day: dateStr, nx: GRID_NX, ny: GRID_NY, data: result.data, min: result.min, max: result.max };
}

export async function fetchCurrents({ day, depth = 0 }) {
  if (depth !== 0) {
    // We do not fabricate subsurface currents.
    return null;
  }
  
  try {
    const dateStr = getDateString(day);
    const [uRes, vRes] = await Promise.all([
      fetchSurface({ variable: 'ucur', day: dateStr }),
      fetchSurface({ variable: 'vcur', day: dateStr })
    ]);
    return { day: dateStr, depth, nx: GRID_NX, ny: GRID_NY, u: uRes.data, v: vRes.data };
  } catch (err) {
    console.warn("Failed to fetch surface currents:", err);
    return null;
  }
}

/* fetchObservations and fetchObservationProfile lived here and had no callers.
 * The second is worth remembering: given any observation id it requested the
 * *model's* column at a hardcoded 15°N 65°E and returned it as that
 * observation's profile. There are no float observations in this project to
 * ask for - the in-situ product is a monthly 1° analysis - so there is nothing
 * for either to return. */

/**
 * Basin-wide skill against independent gridded ARGO, by depth.
 *
 * No point is passed, because no point can be answered. This used to send the
 * clicked lat/lon, and the API scaled every number by a sine of the
 * coordinates - so the panel showed a different "accuracy" wherever you
 * clicked, all of it invented. The measurement is 24 months of basin-wide
 * monthly means on a 1 degree grid; `meta` carries the product and period so
 * the caller can say so.
 */
export async function fetchValidation() {
  return fetchJson(`${ROOT_BASE}/validation`);
}

/**
 * A real 15-level reconstructed profile at a point.
 *
 * This replaces fetchFloat(), which read /api/floats/{id} - 25 synthetic ARGO
 * floats whose temperatures came from an analytic curve and whose RMSE and
 * correlation came from a sine-based PRNG. There are no individual ARGO floats
 * in this project: the observations are a gridded monthly climatology, with no
 * WMO numbers, cycles or trajectories. So this returns what actually exists -
 * the model's own column - and carries no per-point skill numbers, because
 * none have been measured. Basin-wide skill comes from fetchValidation().
 */
export async function fetchProfileAt({ lat, lon, date }) {
  const res = await fetchJson(
    `${ROOT_BASE}/profile/${date}?lat=${lat}&lon=${lon}`
  );
  return {
    date: res.date,
    lat: res.lat,
    lon: res.lon,
    isOcean: res.is_ocean,
    isSynthetic: res.is_synthetic,
    profile: (res.profile || []).map((p) => ({
      depth: p.depth_m,
      ai: p.temp_c,
    })),
  };
}
