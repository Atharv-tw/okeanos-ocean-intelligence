// Scientific colormaps + field helpers (Turbo / Viridis / Haline)
const RAMPS = {
  turbo: ["#30123b", "#4662d8", "#38aaf8", "#1ae4b6", "#a2fc3c", "#faba39", "#e65d0f", "#7a0403"],
  viridis: ["#440154", "#46327e", "#365c8d", "#277f8e", "#1fa187", "#4ac16d", "#a0da39", "#fde725"],
  haline: ["#2a186c", "#295da5", "#1f8f9a", "#3fb878", "#c9d64a", "#f2e85a"],
};

function hexToRgb(hex) {
  const h = hex.replace("#", "");
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
}

export function sampleRamp(t, ramp = "turbo") {
  const stops = RAMPS[ramp] || RAMPS.turbo;
  const x = Math.max(0, Math.min(1, t)) * (stops.length - 1);
  const i = Math.floor(x);
  const f = x - i;
  const a = hexToRgb(stops[i]);
  const b = hexToRgb(stops[Math.min(i + 1, stops.length - 1)]);
  return [
    Math.round(a[0] + (b[0] - a[0]) * f),
    Math.round(a[1] + (b[1] - a[1]) * f),
    Math.round(a[2] + (b[2] - a[2]) * f),
  ];
}

export function rampColor(t, ramp = "turbo") {
  const [r, g, b] = sampleRamp(t, ramp);
  return `rgb(${r},${g},${b})`;
}

export function rampStops(ramp = "turbo", n = 24) {
  return Array.from({ length: n }, (_, i) => rampColor(i / (n - 1), ramp));
}

// Deterministic pseudo field used to paint the region SST map (client-side)
function noise(x, y) {
  return Math.sin(x * 0.6 + y * 0.4) * 0.5 + Math.sin(x * 0.15 - y * 0.9) * 0.3 + Math.cos(y * 0.3) * 0.2;
}

// Surface field value at a lat/lon for a given variable, normalized 0..1
export function fieldValue(lat, lon, variable = "sst") {
  const nlat = (lat - 5) / 25;
  const nlon = (lon - 45) / 60;
  const n = noise(lon * 0.5, lat * 0.5);
  switch (variable) {
    case "sst": {
      // warmer near equator / bay of bengal
      const v = 0.55 + (1 - nlat) * 0.35 + (lon > 78 ? 0.08 : 0) + n * 0.06;
      return Math.max(0, Math.min(1, v));
    }
    case "sss": {
      const v = 0.35 + (lon < 78 ? 0.35 : -0.1) + nlat * 0.1 + n * 0.05;
      return Math.max(0, Math.min(1, v));
    }
    case "ssh":
      return Math.max(0, Math.min(1, 0.5 + n * 0.4 + (nlon - 0.5) * 0.2));
    case "ucur":
      return Math.max(0, Math.min(1, 0.3 + Math.abs(n) * 0.6));
    case "uwind":
      return Math.max(0, Math.min(1, 0.4 + Math.abs(noise(lat, lon)) * 0.5));
    default:
      return 0.5;
  }
}

export const TEMP_MIN = 3.8;
export const TEMP_MAX = 32;
export function tempToNorm(t) {
  return (t - TEMP_MIN) / (TEMP_MAX - TEMP_MIN);
}
