/**
 * The one client for the Okeanos API.
 *
 * This replaces four modules that disagreed with each other: `api.js`,
 * `mapApi.js`, and two generators (`demoApi.js`, `dummyApi.js`) that produced
 * sine-wave temperature fields the interface displayed behind a small badge.
 * There is no generated fallback anywhere in here on purpose. A viewer that
 * draws a plausible field when the backend is down is worse than one that shows
 * an error, because the two look identical.
 *
 * Every field endpoint serves raw float16, not JSON: one 15-level volume is
 * 730 KB binary against ~2.5 MB as float32 JSON, which is the difference
 * between a timeline you can scrub and one you cannot. Land, and cells below
 * the sea floor, arrive as NaN — which float16 carries natively.
 */

/* Both env names, because the two client modules were each reading a different
 * one and only `REACT_APP_BACKEND_URL` is ever set. The map talked to the
 * deployed box while the 3D view talked to localhost, so one screen could be
 * drawing a different checkpoint's output from the next. */
const API_BASE = (
  process.env.REACT_APP_API_URL ||
  process.env.REACT_APP_BACKEND_URL ||
  "https://65.1.95.49.nip.io"
).replace(/\/$/, "");

/** The grid, restated only to validate what the API sends. `/metadata` is the source. */
export const N_LAT = 101;
export const N_LON = 241;
export const RESOLUTION = 0.25;

export class OkeanosError extends Error {}

const UNREACHABLE =
  `Cannot reach the Okeanos API at ${API_BASE}. Start it with ` +
  `"uvicorn okeanos.api.main:app --port 8000", then reload.`;

async function get(path) {
  let response;
  try {
    response = await fetch(`${API_BASE}${path}`);
  } catch {
    throw new OkeanosError(UNREACHABLE);
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    throw new OkeanosError(body?.detail || `The Okeanos API returned ${response.status} for ${path}.`);
  }
  return body;
}

/**
 * float16 decode.
 *
 * `DataView.getFloat16` exists in newer engines but not in every browser this
 * has to run on, so the bit twiddling stays. Subnormals and NaN both matter
 * here: NaN is how the API says "land, or below the sea floor", and treating it
 * as a number would paint the Deccan plateau at the cold end of the ramp.
 */
function decodeFloat16(bits) {
  const exponent = (bits & 0x7c00) >> 10;
  const fraction = bits & 0x03ff;
  const sign = bits & 0x8000 ? -1 : 1;
  if (exponent === 0) return sign * 6.103515625e-5 * (fraction / 1024);
  if (exponent === 0x1f) return fraction ? NaN : sign * Infinity;
  return sign * Math.pow(2, exponent - 15) * (1 + fraction / 1024);
}

/**
 * A float16 payload as a flat Float32Array, with its shape checked twice.
 *
 * The byte-length check is the one that always fires. The X-Shape check only
 * works because the API now sets `expose_headers` — without it the browser
 * hides the header cross-origin, `get("x-shape")` reads null, and the check
 * quietly certifies nothing.
 */
async function getBinary(path, expectedShape) {
  let response;
  try {
    response = await fetch(`${API_BASE}${path}`);
  } catch {
    throw new OkeanosError(UNREACHABLE);
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new OkeanosError(body?.detail || `The Okeanos API returned ${response.status} for ${path}.`);
  }

  const declared = response.headers.get("x-shape");
  if (declared && declared !== expectedShape.join(",")) {
    throw new OkeanosError(
      `${path} declares shape ${declared}; this viewer expects ${expectedShape.join(",")}.`
    );
  }

  const buffer = await response.arrayBuffer();
  const count = expectedShape.reduce((a, b) => a * b, 1);
  if (buffer.byteLength !== count * 2) {
    throw new OkeanosError(
      `${path} returned ${buffer.byteLength} bytes; a ${expectedShape.join("x")} float16 field is ${count * 2}.`
    );
  }

  const raw = new Uint16Array(buffer);
  const out = new Float32Array(count);
  for (let i = 0; i < count; i++) out[i] = decodeFloat16(raw[i]);
  return out;
}

/**
 * Grid, model identity and the span of dates on disk.
 *
 * The date range is derived from the split boundaries rather than hardcoded.
 * The old viewer typed "2010-01-01" and "2022-12-31" into two components; when
 * the archive changes, a hardcoded range asks for a date that 404s.
 */
export async function fetchMetadata() {
  const meta = await get("/metadata");

  if (meta.grid_shape?.join(",") !== `${N_LAT},${N_LON}`) {
    throw new OkeanosError(
      `The API serves a ${meta.grid_shape?.join("x")} grid. This viewer is built for the ` +
        `North Indian Ocean ${N_LAT}x${N_LON} node grid.`
    );
  }
  if (!meta.model_loaded) {
    throw new OkeanosError(
      "The API has no trained checkpoint loaded, so every temperature it returns would be " +
        "an untrained network's activations. The viewer will not display them."
    );
  }
  if (meta.stage !== "B") {
    throw new OkeanosError(
      `The API is serving Stage ${meta.stage} (${meta.in_channels} input channels). Stage A ` +
        "inputs are derived from the target's own ocean model, which makes the reconstruction " +
        "circular. Only Stage B satellite inputs are displayed."
    );
  }

  const splits = meta.splits || {};
  const bounds = Object.values(splits).flat().filter(Boolean).sort();

  return {
    domain: { ...meta.domain },
    depths: meta.depths,
    inputVars: meta.input_vars,
    inChannels: meta.in_channels,
    stage: meta.stage,
    modelArch: meta.model_arch,
    checkpointId: meta.checkpoint_id,
    fingerprint: meta.checkpoint_fingerprint,
    trainingYears: meta.training_years,
    splits,
    minDate: bounds[0],
    maxDate: bounds[bounds.length - 1],
  };
}

/** One reconstructed temperature level, flat [lat*N_LON + lon], NaN off-water. */
export function fetchSlice(date, depthM) {
  return getBinary(`/slice/${encodeURIComponent(date)}/${depthM}`, [N_LAT, N_LON]);
}

/** One surface input channel, flat. `variable` must be one of metadata.inputVars. */
export function fetchField(date, variable) {
  return getBinary(`/field/${encodeURIComponent(date)}/${encodeURIComponent(variable)}`, [N_LAT, N_LON]);
}

/** The GLORYS target at a level — the reanalysis the model was trained against. */
export function fetchReference(date, depthM) {
  return getBinary(`/reference/${encodeURIComponent(date)}/${depthM}`, [N_LAT, N_LON]);
}

/**
 * The whole 15-level volume for a date, flat [depth][lat][lon].
 *
 * 730 KB. Only the basin view needs it — it hangs all fifteen levels in space
 * at once so you can descend through them. The per-point column view asks
 * `fetchProfile` instead, which is about a kilobyte.
 */
export function fetchVolume(date) {
  return getBinary(`/volume/${encodeURIComponent(date)}`, [15, N_LAT, N_LON]);
}

/**
 * The reconstructed column at one point: 15 depths, one temperature each.
 *
 * The subsurface view is a single 0.25° cell, so this is all it needs — about
 * a kilobyte against the 730 KB of `/volume`, which shipped the whole basin at
 * every level to read one column out of it. The 3D stack and the profile chart
 * both render this same array, so they cannot disagree.
 *
 * `temp_c` is null where the level is below the sea floor, and the caller must
 * render that as absent rather than as a temperature.
 */
export async function fetchProfile(date, lat, lon) {
  const params = new URLSearchParams({ lat: String(lat), lon: String(lon) });
  const body = await get(`/profile/${encodeURIComponent(date)}?${params}`);
  if (!body.model_loaded || body.is_synthetic) {
    throw new OkeanosError(
      "The API has no trained checkpoint loaded, so this column would be an untrained " +
        "network's activations. The viewer will not display it."
    );
  }
  return body;
}

/**
 * The GLORYS column at the same point — what the model was trained to match.
 *
 * Shown beside the reconstruction because it is informative, and labelled as
 * the training target because it is not validation: agreement with the thing
 * you were fitted to is not evidence of skill. ARGO is the independent series.
 */
export async function fetchReferenceProfile(date, lat, lon) {
  const params = new URLSearchParams({ lat: String(lat), lon: String(lon) });
  return get(`/reference-profile/${encodeURIComponent(date)}?${params}`);
}

/**
 * Basin-wide skill against independent ARGO, by depth.
 *
 * Read from `reports/argo_validation.csv`, never computed live. These are
 * whole-basin numbers over 24 contemporaneous months of 2020–21; they are not
 * the error at any particular point, and the UI must not imply they are.
 * `rmse` is null at 0 m, where the comparison was not made — served as null
 * rather than 0, since a zero would read as a perfect score.
 *
 * Note that ARGO now covers 2022 on disk, which makes it *possible* to compute
 * a held-out skill number. The viewer never does. `okeanos.score` refuses a
 * second scoring of the test split for the same reason.
 */
export async function fetchValidation() {
  const body = await get("/validation");
  return body.stats || [];
}

/**
 * The observed ARGO column at a point, for the date's calendar month.
 *
 * Gridded ARGO (Roemmich-Gilson): a monthly optimal interpolation onto a 1°
 * grid, not individual float profiles. The API returns `available: false` with
 * a `reason` rather than an error when a month or a cell has no coverage — the
 * two cases mean different things and the UI says which.
 */
export async function fetchArgoProfile(date, lat, lon) {
  const params = new URLSearchParams({ lat: String(lat), lon: String(lon) });
  return get(`/argo/${encodeURIComponent(date)}?${params}`);
}

/** Which months the gridded ARGO record covers, so the timeline can mark them. */
export function fetchArgoCoverage() {
  return get("/argo/coverage");
}

/** Nearest grid node index pair for a coordinate, clamped to the domain. */
export function toIndices(lat, lon, domain) {
  const i = Math.round((lat - domain.lat_min) / domain.resolution);
  const j = Math.round((lon - domain.lon_min) / domain.resolution);
  return [
    Math.max(0, Math.min(N_LAT - 1, i)),
    Math.max(0, Math.min(N_LON - 1, j)),
  ];
}

/** The exact node coordinate nearest a click. */
export function snapToNode(lat, lon, domain) {
  const [i, j] = toIndices(lat, lon, domain);
  return {
    lat: +(domain.lat_min + i * domain.resolution).toFixed(2),
    lon: +(domain.lon_min + j * domain.resolution).toFixed(2),
  };
}

/** Value of a flat field at a node, or null where the API sent NaN. */
export function valueAt(field, lat, lon, domain) {
  if (!field) return null;
  const [i, j] = toIndices(lat, lon, domain);
  const v = field[i * N_LON + j];
  return Number.isFinite(v) ? v : null;
}

/**
 * Which split a date falls in.
 *
 * A reconstruction on a 2015 date is a fit to data the model trained on;
 * one on a 2022 date is genuinely out of sample. Showing them identically
 * overstates the second by association, so the viewer labels every date.
 */
export function splitOf(date, splits) {
  for (const [name, [from, to]] of Object.entries(splits || {})) {
    if (date >= from && date <= to) return name;
  }
  return null;
}
