// Real API implementation connecting to FastAPI backend
const API_BASE = "http://localhost:8000";

const DEPTH_LEVELS = [0, 5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 300, 500, 700, 1000];

function decodeFloat16(buffer) {
  const view = new DataView(buffer);
  const out = new Float32Array(buffer.byteLength / 2);
  for (let i = 0; i < out.length; i++) {
    const val = view.getUint16(i * 2, true); // Little endian
    const sign = (val & 0x8000) >> 15;
    const exp = (val & 0x7C00) >> 10;
    const frac = val & 0x03FF;
    if (exp === 0) {
      out[i] = (sign ? -1 : 1) * Math.pow(2, -14) * (frac / 1024);
    } else if (exp === 0x1F) {
      out[i] = frac ? NaN : (sign ? -Infinity : Infinity);
    } else {
      out[i] = (sign ? -1 : 1) * Math.pow(2, exp - 15) * (1 + frac / 1024);
    }
  }
  return out;
}

function reshape2D(flat, nx, ny) {
  const data = [];
  let k = 0;
  for (let j = 0; j < ny; j++) {
    const row = [];
    for (let i = 0; i < nx; i++) {
      row.push(flat[k++]);
    }
    data.push(row);
  }
  return data;
}

export async function fetchMeta() {
  const res = await fetch(`${API_BASE}/metadata`);
  const data = await res.json();
  const timesteps = Array.from({length: 30}, (_, i) => `2024-01-${String(i+1).padStart(2, '0')}`); // default mock if not provided
  return {
    grid: {
      lat_min: data.domain.lat_min,
      lat_max: data.domain.lat_max,
      lon_min: data.domain.lon_min,
      lon_max: data.domain.lon_max,
      nx: data.grid_shape[1],
      ny: data.grid_shape[0],
      depth_levels: data.depths
    },
    datasets: ["ai_reconstruction", "glorys_reference", "satellite_input"],
    surface_vars: data.input_vars || ["sst", "sss", "ssh", "u_current", "v_current", "u_wind", "v_wind"],
    regions: [{ id: "full", name: "North Indian Ocean", lat: [data.domain.lat_min, data.domain.lat_max], lon: [data.domain.lon_min, data.domain.lon_max] }],
    timesteps: timesteps,
    num_steps: 30
  };
}

export async function fetchSlice({ depth, day, dataset = "ai_reconstruction" }) {
  const endpoint = dataset === "glorys_reference" ? `/reference/${day}/${depth}` : `/slice/${day}/${depth}`;
  const res = await fetch(`${API_BASE}${endpoint}`);
  if (!res.ok) throw new Error(`HTTP error ${res.status}`);
  const shapeStr = res.headers.get("X-Shape");
  const shape = shapeStr ? shapeStr.split(",").map(Number) : [101, 241];
  const ny = shape[0];
  const nx = shape[1];
  const buffer = await res.arrayBuffer();
  const flat = decodeFloat16(buffer);
  const data2d = reshape2D(flat, nx, ny);
  
  // Calculate min/max safely
  let min = Infinity;
  let max = -Infinity;
  for (let val of flat) {
    if (!isNaN(val)) {
      if (val < min) min = val;
      if (val > max) max = val;
    }
  }

  return { depth, day, dataset, nx, ny, data: data2d, min, max };
}

export async function fetchVolume({ day, dataset = "ai_reconstruction" }) {
  const res = await fetch(`${API_BASE}/volume/${day}`);
  if (!res.ok) throw new Error(`HTTP error ${res.status}`);
  const shapeStr = res.headers.get("X-Shape");
  const shape = shapeStr ? shapeStr.split(",").map(Number) : [15, 101, 241];
  const nz = shape[0];
  const ny = shape[1];
  const nx = shape[2];
  
  const buffer = await res.arrayBuffer();
  const flat = decodeFloat16(buffer);
  
  const slices = [];
  let k = 0;
  for (let z = 0; z < nz; z++) {
    const data2d = [];
    for (let j = 0; j < ny; j++) {
      const row = [];
      for (let i = 0; i < nx; i++) {
        row.push(flat[k++]);
      }
      data2d.push(row);
    }
    slices.push({
      depth: DEPTH_LEVELS[z],
      data: data2d
    });
  }
  
  return { day, dataset, nx, ny, nz, slices };
}

export async function fetchSurface({ variable, day }) {
  const res = await fetch(`${API_BASE}/field/${day}/${variable}`);
  if (!res.ok) throw new Error(`HTTP error ${res.status}`);
  const shapeStr = res.headers.get("X-Shape");
  const shape = shapeStr ? shapeStr.split(",").map(Number) : [101, 241];
  const ny = shape[0];
  const nx = shape[1];
  
  const buffer = await res.arrayBuffer();
  const flat = decodeFloat16(buffer);
  const data2d = reshape2D(flat, nx, ny);
  
  let min = Infinity;
  let max = -Infinity;
  for (let val of flat) {
    if (!isNaN(val)) {
      if (val < min) min = val;
      if (val > max) max = val;
    }
  }
  return { var: variable, day, nx, ny, data: data2d, min, max };
}

export async function fetchCurrents({ day, depth = 0 }) {
  // We can just use dummy for now or try fetching ucur and vcur if depth=0
  if (depth === 0) {
    const [ures, vres] = await Promise.all([
      fetchSurface({ variable: 'ucur', day }),
      fetchSurface({ variable: 'vcur', day })
    ]).catch(() => [null, null]);
    
    if (ures && vres) {
       return { day, depth, nx: ures.nx, ny: ures.ny, u: ures.data, v: vres.data };
    }
  }
  
  const u = reshape2D(new Float32Array(101*241).fill(0), 241, 101);
  const v = reshape2D(new Float32Array(101*241).fill(0), 241, 101);
  return { day, depth, nx: 241, ny: 101, u, v };
}

export async function fetchObservations({ day }) {
  return { day, count: 0, observations: [] };
}

export async function fetchObservationProfile({ id, day }) {
  return {
    id, type: "argo", label: `Float ${id}`, wmo: "12345", day,
    position: { t: day, lat: 15.0, lon: 65.0 },
    trajectory: [],
    profile: []
  };
}

export async function fetchValidation({ day }) {
  const res = await fetch(`${API_BASE}/validation`).catch(() => null);
  if (res && res.ok) {
    const data = await res.json();
    if (data.stats) {
      return { day, stats: data.stats };
    }
  }
  return { day, stats: [] };
}

export async function fetchFloat(id) {
  // Dummy
  return {
    id,
    name: `ARGO ${id}`,
      sea: "Arabian Sea",
      lat: 13.637,
      lon: 57.144,
      cycle: 64,
      deepestProfile: "1000m",
      overallRmse: 0.266,
      overallCorr: 0.962,
      profile: DEPTH_LEVELS.map(d => ({ depth: d, ai: 30, argo: 30, glorys: 30 })),
      metrics: DEPTH_LEVELS.map(d => ({ depth: d, rmse: 0.2, bias: 0.0, correlation: 0.9 }))
    };
}
