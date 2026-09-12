const API_BASE = (process.env.REACT_APP_API_URL || "https://65.1.95.49.nip.io").replace(/\/$/, "");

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

/**
 * A float16 field from a binary endpoint, as rows of [lat][lon].
 *
 * /slice, /field, /volume and /reference serve raw Float16Array buffers, not
 * JSON: one volume is 730 KB binary against ~2.5 MB as float32 JSON, which is
 * the difference between a timeline you can scrub and one you cannot. Land and
 * cells below the sea floor arrive as NaN, which float16 carries natively.
 */
async function requestFloat16Grid(path, nLat, nLon) {
  let response;
  try {
    response = await fetch(`${API_BASE}${path}`);
  } catch {
    throw new MapDataError("Cannot reach the Okeanos API. Start it on port 8000, then reload the map.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new MapDataError(body?.detail || `The Okeanos API returned ${response.status}.`);
  }

  const buffer = await response.arrayBuffer();
  const expected = nLat * nLon * 2;
  if (buffer.byteLength !== expected) {
    throw new MapDataError(
      `Expected ${expected} bytes for a ${nLat}x${nLon} float16 field, got ${buffer.byteLength}.`
    );
  }

  const view = new DataView(buffer);
  const rows = [];
  let offset = 0;
  for (let i = 0; i < nLat; i++) {
    const row = new Array(nLon);
    for (let j = 0; j < nLon; j++) {
      row[j] = decodeFloat16(view.getUint16(offset, true));
      offset += 2;
    }
    rows.push(row);
  }
  return rows;
}

function decodeFloat16(bits) {
  const sign = (bits & 0x8000) ? -1 : 1;
  const exponent = (bits & 0x7c00) >> 10;
  const fraction = bits & 0x03ff;
  if (exponent === 0) return sign * Math.pow(2, -14) * (fraction / 1024);
  if (exponent === 0x1f) return fraction ? NaN : sign * Infinity;
  return sign * Math.pow(2, exponent - 15) * (1 + fraction / 1024);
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
    throw new MapDataError(
      `Unsupported grid shape ${metadata.grid_shape}. This viewer requires the North Indian Ocean 101x241 grid.`
    );
  }
  // Stage A is GLORYS predicting GLORYS. Checked once, here, rather than on
  // every field: /metadata is the only response that carries it.
  if (metadata.stage !== "B") {
    throw new MapDataError(
      "The API is not serving the Stage B satellite-input model. The map will only display Stage B fields."
    );
  }
  if (!metadata.model_loaded) {
    throw new MapDataError("The API has no trained checkpoint loaded.");
  }

  return {
    domain: { lat_min: 5.0, lat_max: 30.0, lon_min: 45.0, lon_max: 105.0, resolution: 0.25 },
    depths: metadata.depths
  };
}

export async function fetchTemperatureSlice({ date, depthM }) {
  const data = await requestFloat16Grid(
    `/slice/${encodeURIComponent(date)}/${depthM}`, 101, 241
  );
  return { shape: [101, 241], data };
}

export async function fetchSurfaceField({ date, variable }) {
  const data = await requestFloat16Grid(
    `/field/${encodeURIComponent(date)}/${variable}`, 101, 241
  );
  return { shape: [101, 241], data };
}

export async function fetchTemperatureProfile({ date, lat, lon }) {
  const params = new URLSearchParams({ lat: String(lat), lon: String(lon) });
  const payload = await request(`/profile/${encodeURIComponent(date)}?${params}`);
  requireTrainedModel(payload);
  // No fabricated fallback. This used to return `ai: 26 - d/100` on any error,
  // so an unreachable API and a working one drew the same curve.
  return {
    ...payload,
    profile: (payload.profile || []).map((p) => ({ depth: p.depth_m, ai: p.temp_c })),
  };
}
