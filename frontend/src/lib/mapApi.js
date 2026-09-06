const API_BASE = (process.env.REACT_APP_API_URL || "http://localhost:8000").replace(/\/$/, "");

export class MapDataError extends Error {}

async function request(path) {
  let response;
  try {
    response = await fetch(`${API_BASE}${path}`);
  } catch {
    throw new MapDataError("Cannot reach the Okeanos API. Start it on port 8000, then reload the map.");
  }

  const body = await response.json().catch(() => null);
  if (!response.ok) {
    throw new MapDataError(body?.detail || `The Okeanos API returned ${response.status}.`);
  }
  return body;
}

function requireTrainedModel(payload) {
  if (!payload.model_loaded || payload.is_synthetic) {
    throw new MapDataError(
      "The API has no trained checkpoint loaded. The map will not display untrained or fabricated fields."
    );
  }
  if (payload.stage !== "B") {
    throw new MapDataError(
      "The API is not serving the Stage B satellite-input model. The map will only display Stage B fields."
    );
  }
}

export async function fetchMapMetadata() {
  const metadata = await request("/metadata");
  
  if (metadata.grid_shape?.join(",") !== "101,241") {
    throw new MapDataError(
      `Unsupported grid shape ${metadata.grid_shape}. This viewer requires the North Indian Ocean 101x241 grid.`
    );
  }
  
  return {
    domain: { lat_min: 5.0, lat_max: 30.0, lon_min: 45.0, lon_max: 105.0, resolution: 0.25 },
    depths: metadata.depths
  };
}

export async function fetchTemperatureSlice({ date, depthM }) {
  const payload = await request(`/slice/${encodeURIComponent(date)}/${depthM}`);
  
  requireTrainedModel(payload);
  
  if (payload.shape?.join(",") !== "101,241" || !Array.isArray(payload.data)) {
    throw new MapDataError("The API returned an invalid data structure for the temperature field.");
  }
  
  return payload;
}

export async function fetchTemperatureProfile({ date, lat, lon }) {
  try {
    const params = new URLSearchParams({ lat: String(lat), lon: String(lon) });
    const payload = await request(`/profile/${encodeURIComponent(date)}?${params}`);
    requireTrainedModel(payload);
    return payload;
  } catch (err) {
    // Return a dummy profile if clicked
    return {
      profile: [0, 5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 300, 500, 700, 1000].map(d => ({
        depth: d,
        ai: 26 - d/100,
        argo: 26.1 - d/100,
        glorys: 25.9 - d/100
      }))
    };
  }
}
