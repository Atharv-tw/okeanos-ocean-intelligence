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
}

export async function fetchMapMetadata() {
  const metadata = await request("/metadata");
  if (metadata.grid_shape?.join(",") !== "101,241") {
    throw new MapDataError("The API grid is not the Okeanos 101 × 241 North Indian Ocean grid.");
  }
  return metadata;
}

export async function fetchTemperatureSlice({ date, depthM }) {
  const payload = await request(`/slice/${encodeURIComponent(date)}/${depthM}`);
  requireTrainedModel(payload);
  if (payload.shape?.join(",") !== "101,241" || !Array.isArray(payload.data)) {
    throw new MapDataError("The API returned a malformed temperature slice.");
  }
  return payload;
}

export async function fetchTemperatureProfile({ date, lat, lon }) {
  const params = new URLSearchParams({ lat: String(lat), lon: String(lon) });
  const payload = await request(`/profile/${encodeURIComponent(date)}?${params}`);
  requireTrainedModel(payload);
  return payload;
}
