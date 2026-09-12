import { DataUtils } from 'three';

const ROOT_BASE = process.env.REACT_APP_BACKEND_URL || "http://localhost:8000";
const API_BASE = `${ROOT_BASE}/api`;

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
      stage: meta.stage || "B",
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

export async function fetchVolume({ day, dataset = "ai" }) {
  const dateStr = getDateString(day);
  const endpoint = dataset === "glorys_reference" ? `/reference/${dateStr}/0` : `/volume/${dateStr}`;
  // Note: if user asks for glorys reference volume, our backend currently only has /reference/date/depth.
  // The current UI uses /volume/{day} predominantly.
  const url = `${ROOT_BASE}${endpoint}`;
  
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Failed to fetch volume from ${url}`);
  
  const buffer = await response.arrayBuffer();
  
  const nz = DEPTH_LEVELS.length;
  const expectedBytes = nz * GRID_NX * GRID_NY * 2;
  const singleSliceBytes = GRID_NX * GRID_NY * 2;
  
  if (buffer.byteLength !== expectedBytes && buffer.byteLength !== singleSliceBytes) {
    throw new Error(`Invalid volume payload length. Expected ${expectedBytes} or ${singleSliceBytes} but got ${buffer.byteLength}`);
  }

  const uint16 = new Uint16Array(buffer);
  const slices = [];
  const pointsPerSlice = GRID_NX * GRID_NY;
  
  const isSingleSlice = buffer.byteLength === singleSliceBytes;
  
  for (let d = 0; d < nz; d++) {
    const data = [];
    // If it's a single slice (like GLORYS fallback), just reuse offset 0
    const offset = isSingleSlice ? 0 : d * pointsPerSlice;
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

export async function fetchObservations({ day }) {
  const dateStr = getDateString(day);
  // Convert YYYY-MM-DD to YYYY-MM
  const month = dateStr.substring(0, 7);
  return fetchJson(`${ROOT_BASE}/observations/${month}`).catch((err) => {
    console.warn("Observations not fully supported natively. Returning empty array.", err);
    return { observations: [] };
  });
}

export async function fetchObservationProfile({ id, day }) {
  const dateStr = getDateString(day);
  return fetchJson(`${ROOT_BASE}/profile/${dateStr}?lat=15.0&lon=65.0`).catch((err) => {
     console.warn("Raw profiles unsupported", err);
     return null;
  });
}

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
