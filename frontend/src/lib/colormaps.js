/**
 * The colormaps for different field variables.
 *
 * Direction is the same for all of them: brighter means more. They differ by hue
 * so the active layer is identifiable at a glance, not to encode anything.
 */

const RAMPS = {
  // Blue -> magenta -> orange -> yellow. The standard look for ocean temperature.
  thermal: ["#04162b", "#26307f", "#6b478d", "#a75f82", "#e07a5f", "#f6a83c", "#f2ec6b"],
  // Indigo -> teal -> green -> straw. Salinity.
  haline: ["#181a4d", "#15437f", "#1c7183", "#2f9a77", "#68bd68", "#b3d365", "#f6ee9b"],
  // Violet -> rose -> sand. Sea surface height.
  dense: ["#120a2a", "#3b2a6b", "#6f4599", "#a463a1", "#cd8ba4", "#e8b8b2", "#f7e3ce"],
  // Deep green -> chartreuse. Current speed.
  speed: ["#04150f", "#0f3a2a", "#1a6042", "#398853", "#6bab5b", "#a9cc63", "#e9e781"],
  // Plum -> amber. Wind speed.
  amp: ["#17091c", "#46163a", "#7a2843", "#a8483d", "#cc7643", "#e3a765", "#f4dda6"],
};

export const RAMP_NAMES = Object.keys(RAMPS);

function hexToRgb(hex) {
  const h = hex.replace("#", "");
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
}

const RGB_STOPS = Object.fromEntries(
  Object.entries(RAMPS).map(([name, stops]) => [name, stops.map(hexToRgb)])
);

/** Ramp colour at t in [0,1] as [r,g,b], or null when t is not finite. */
export function sampleRamp(t, rampName = "thermal") {
  const stops = RGB_STOPS[rampName] || RGB_STOPS.thermal;
  if (!Number.isFinite(t)) return null;
  const x = Math.max(0, Math.min(1, t)) * (stops.length - 1);
  const i = Math.floor(x);
  const f = x - i;
  const a = stops[i];
  const b = stops[Math.min(i + 1, stops.length - 1)];
  return [
    Math.round(a[0] + (b[0] - a[0]) * f),
    Math.round(a[1] + (b[1] - a[1]) * f),
    Math.round(a[2] + (b[2] - a[2]) * f),
  ];
}

const LUTS = new Map();

export function rampLUT(rampName = "thermal") {
  const key = RAMPS[rampName] ? rampName : "thermal";
  let lut = LUTS.get(key);
  if (lut) return lut;
  lut = new Uint8Array(256 * 3);
  for (let i = 0; i < 256; i++) {
    const [r, g, b] = sampleRamp(i / 255, key);
    lut[i * 3] = r;
    lut[i * 3 + 1] = g;
    lut[i * 3 + 2] = b;
  }
  LUTS.set(key, lut);
  return lut;
}

export function rampCss(rampName = "thermal") {
  const stops = RAMPS[rampName] || RAMPS.thermal;
  return `linear-gradient(to right, ${stops.join(", ")})`;
}

export function colorFor(value, min, max, rampName) {
  if (!Number.isFinite(value)) return null;
  const rgb = sampleRamp((value - min) / (max - min || 1), rampName);
  return rgb ? `rgb(${rgb[0]},${rgb[1]},${rgb[2]})` : null;
}

const HIST_BINS = 2048;

export function fieldRange(fields, loPct = 2, hiPct = 98) {
  const list = Array.isArray(fields) ? fields : [fields];

  let min = Infinity;
  let max = -Infinity;
  let count = 0;
  for (const field of list) {
    if (!field) continue;
    for (let i = 0; i < field.length; i++) {
      const v = field[i];
      if (!Number.isFinite(v)) continue;
      if (v < min) min = v;
      if (v > max) max = v;
      count++;
    }
  }
  if (count === 0) return null;
  if (min === max) return { min: min - 0.5, max: max + 0.5, count };

  const hist = new Int32Array(HIST_BINS);
  const scale = (HIST_BINS - 1) / (max - min);
  for (const field of list) {
    if (!field) continue;
    for (let i = 0; i < field.length; i++) {
      const v = field[i];
      if (Number.isFinite(v)) hist[(v - min) * scale + 0.5 | 0]++;
    }
  }

  const atPercentile = (pct) => {
    const target = (pct / 100) * count;
    let seen = 0;
    for (let b = 0; b < HIST_BINS; b++) {
      seen += hist[b];
      if (seen >= target) return min + b / scale;
    }
    return max;
  };

  const lo = atPercentile(loPct);
  const hi = atPercentile(hiPct);
  return lo === hi ? { min: lo - 0.5, max: hi + 0.5, count } : { min: lo, max: hi, count };
}

export function fieldToRGBA(field, { nLat, nLon, min, max, ramp, flipRows }) {
  const lut = rampLUT(ramp);
  const px = new Uint8ClampedArray(nLat * nLon * 4);
  const scale = 255 / (max - min || 1);

  for (let i = 0; i < nLat; i++) {
    const row = flipRows ? nLat - 1 - i : i;
    const src = i * nLon;
    const dst = row * nLon;
    for (let j = 0; j < nLon; j++) {
      const v = field[src + j];
      const o = (dst + j) * 4;
      if (v !== v) continue; 
      let t = (v - min) * scale;
      t = t < 0 ? 0 : t > 255 ? 255 : t | 0;
      const l = t * 3;
      px[o] = lut[l];
      px[o + 1] = lut[l + 1];
      px[o + 2] = lut[l + 2];
      px[o + 3] = 255;
    }
  }

  bleedIntoTransparent(px, nLon, nLat);
  return px;
}

export function paintFieldForMap(field, opts) {
  const px = fieldToRGBA(field, { ...opts, flipRows: true });
  return new ImageData(px, opts.nLon, opts.nLat);
}

function bleedIntoTransparent(px, w, h) {
  const source = px.slice();
  const neighbours = [-1, 1, -w, w, -w - 1, -w + 1, w - 1, w + 1];
  const n = w * h;
  for (let p = 0; p < n; p++) {
    const o = p * 4;
    if (source[o + 3] !== 0) continue;
    for (let k = 0; k < neighbours.length; k++) {
      const q = p + neighbours[k];
      if (q < 0 || q >= n) continue;
      const qo = q * 4;
      if (source[qo + 3] === 0) continue;
      px[o] = source[qo];
      px[o + 1] = source[qo + 1];
      px[o + 2] = source[qo + 2];
      break;
    }
  }
}
