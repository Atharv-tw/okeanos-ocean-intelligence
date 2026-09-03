import axios from "axios";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
export const API = `${BACKEND_URL}/api`;

export async function fetchConfig() {
  try {
    const { data } = await axios.get(`${API}/config`);
    return data;
  } catch (e) {
    console.warn("fetchConfig failed, returning dummy data");
    return {
      fallback: true,
      variables: [
        { key: "sst", label: "SST" },
        { key: "sss", label: "SSS" },
        { key: "ssh", label: "SSH/SLA" },
        { key: "u_current", label: "U/V Current" }
      ],
      depthLayers: [
        { label: "0m" },
        { label: "10m" },
        { label: "50m" },
        { label: "100m" },
        { label: "500m" },
        { label: "1000m" }
      ],
      observationDates: ["2024-06-15", "2024-06-16"],
      datasets: [
        { key: "ai", label: "AI RECONSTRUCTION", desc: "Subsurface field reconstructed" },
        { key: "glorys", label: "GLORYS REFERENCE", desc: "Physical reanalysis reference" }
      ],
      zones: [
        { key: "epipelagic", label: "Epipelagic", desc: "0-200m" },
        { key: "mesopelagic", label: "Mesopelagic", desc: "200-1000m" }
      ]
    };
  }
}

export async function fetchFloats() {
  try {
    const { data } = await axios.get(`${API}/floats`);
    return data;
  } catch (e) {
    console.warn("fetchFloats failed, returning dummy data");
    return [];
  }
}

export async function fetchFloat(id) {
  try {
    const { data } = await axios.get(`${API}/floats/${id}`);
    return data;
  } catch (e) {
    console.warn("fetchFloat failed, returning dummy data for", id);
    return {
      id,
      name: `ARGO ${id.replace(/\D/g, '') || '5900411'}`,
      sea: "Arabian Sea",
      lat: 13.637,
      lon: 57.144,
      cycle: 64,
      deepestProfile: "1000m",
      overallRmse: 0.266,
      overallCorr: 0.962,
      profile: [0, 5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 300, 500, 700, 1000].map(d => ({
        depth: d,
        ai: 30.1 - d/100,
        argo: 30.08 - d/100,
        glorys: 30.13 - d/100
      })),
      metrics: [0, 5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 300, 500, 700, 1000].map(d => ({
        depth: d,
        rmse: 0.21 + Math.random()*0.1,
        bias: 0.02,
        r: 0.962
      }))
    };
  }
}

// Dummy data implementation of api.js
const GRID_NX = 60;
const GRID_NY = 32;
const DEPTH_LEVELS = [0, 5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 300, 500, 700, 1000];

function generate2DArray(nx, ny, valueFn) {
  const data = [];
  for (let j = 0; j < ny; j++) {
    const row = [];
    for (let i = 0; i < nx; i++) {
      row.push(valueFn(i, j));
    }
    data.push(row);
  }
  return data;
}

export async function fetchMeta() {
  const timesteps = Array.from({length: 30}, (_, i) => `2024-01-${String(i+1).padStart(2, '0')}`);
  return {
    grid: {
      lat_min: 5.0, lat_max: 30.0, lon_min: 45.0, lon_max: 105.0,
      nx: GRID_NX, ny: GRID_NY, depth_levels: DEPTH_LEVELS
    },
    datasets: ["ai_reconstruction", "glorys_reference", "satellite_input"],
    surface_vars: ["sst", "sss", "ssh", "u_current", "v_current", "u_wind", "v_wind"],
    regions: [{ id: "full", name: "North Indian Ocean", lat: [5, 30], lon: [45, 105] }],
    timesteps,
    num_steps: 30
  };
}

export async function fetchSlice({ depth, day, dataset = "ai_reconstruction" }) {
  const data = generate2DArray(GRID_NX, GRID_NY, (i, j) => 20 + Math.sin(i*0.1) + Math.cos(j*0.1) - depth/100);
  return { depth, day, dataset, nx: GRID_NX, ny: GRID_NY, data, min: 10, max: 30 };
}

export async function fetchVolume({ day, dataset = "ai_reconstruction" }) {
  const slices = DEPTH_LEVELS.map(d => ({
    depth: d,
    data: generate2DArray(GRID_NX, GRID_NY, (i, j) => 20 + Math.sin(i*0.1) + Math.cos(j*0.1) - d/100)
  }));
  return { day, dataset, nx: GRID_NX, ny: GRID_NY, slices };
}

export async function fetchSurface({ variable, day }) {
  let data;
  if (variable.includes('current') || variable.includes('wind')) {
    data = generate2DArray(GRID_NX, GRID_NY, (i, j) => Math.sin(i*0.2 + day*0.1) * 0.5);
  } else {
    data = generate2DArray(GRID_NX, GRID_NY, (i, j) => 25 + Math.sin(i*0.1) + Math.cos(j*0.1));
  }
  return { var: variable, day, nx: GRID_NX, ny: GRID_NY, data, min: -1, max: 30 };
}

export async function fetchCurrents({ day, depth = 0 }) {
  const u = generate2DArray(GRID_NX, GRID_NY, (i, j) => Math.sin(i*0.2 + day*0.1) * 0.5);
  const v = generate2DArray(GRID_NX, GRID_NY, (i, j) => Math.cos(j*0.2 + day*0.1) * 0.5);
  return { day, depth, nx: GRID_NX, ny: GRID_NY, u, v };
}

export async function fetchObservations({ day }) {
  return {
    day, count: 2, observations: [
      { id: "argo_001", type: "argo", label: "Argo Float #001", wmo: "2901234", lat: 15.0, lon: 65.0 },
      { id: "glider_001", type: "glider", label: "Glider #001", wmo: "2905678", lat: 12.0, lon: 85.0 }
    ]
  };
}

export async function fetchObservationProfile({ id, day }) {
  const profile = DEPTH_LEVELS.map(d => ({
    depth: d,
    observed: 25 - d/100 + Math.random(),
    ai_reconstructed: 25 - d/100,
    glorys: 25 - d/100 + 0.5
  }));
  return {
    id, type: "argo", label: "Mock Obs", wmo: "12345", day,
    position: { t: day, lat: 15.0, lon: 65.0 },
    trajectory: [{ t: day, lat: 15.0, lon: 65.0 }],
    profile
  };
}

export async function fetchValidation({ day }) {
  const stats = DEPTH_LEVELS.map(d => ({
    depth: d, rmse: 0.5, bias: 0.1, correlation: 0.9, n_obs: 50
  }));
  return { day, stats };
}
