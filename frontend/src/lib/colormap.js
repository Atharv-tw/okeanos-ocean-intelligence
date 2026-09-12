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

/* A generated `fieldValue(lat, lon, variable)` lived here: sines of the
 * coordinates shaped into something that looked like SST, SSS, SSH and
 * currents, used to paint the map before the API existed. Nothing calls it now
 * and nothing should - the fields come from /field and /slice. */

export const TEMP_MIN = 3.8;
export const TEMP_MAX = 32;
export function tempToNorm(t) {
  return (t - TEMP_MIN) / (TEMP_MAX - TEMP_MIN);
}
