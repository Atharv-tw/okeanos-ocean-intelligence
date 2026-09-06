// Color palettes for temperature/salinity/etc. RdYlBu reversed = thermal
export const THERMAL = [
  "#313695", "#4575b4", "#74add1", "#abd9e9", "#e0f3f8",
  "#ffffbf", "#fee090", "#fdae61", "#f46d43", "#d73027", "#a50026",
];

export const VIRIDIS = [
  "#440154", "#482878", "#3e4989", "#31688e", "#26828e",
  "#1f9e89", "#35b779", "#6ece58", "#b5de2b", "#fde725",
];

export const CIVIDIS = [
  "#00204d", "#213d6b", "#555b6c", "#7b7a77", "#a59c74",
  "#d3c064", "#ffea46",
];

export const PALETTES = { thermal: THERMAL, viridis: VIRIDIS, cividis: CIVIDIS };

function hexToRgb(hex) {
  if (!hex || typeof hex !== 'string') return [0, 0, 0];
  const h = hex.replace("#", "");
  return [
    parseInt(h.substring(0, 2), 16) || 0,
    parseInt(h.substring(2, 4), 16) || 0,
    parseInt(h.substring(4, 6), 16) || 0,
  ];
}

export function sampleColor(t, palette = THERMAL) {
  if (isNaN(t) || t === null) return [0, 0, 0];
  const clamped = Math.max(0, Math.min(1, t));
  const scaled = clamped * (palette.length - 1);
  const i = Math.floor(scaled);
  const f = scaled - i;
  const a = hexToRgb(palette[i]);
  const b = hexToRgb(palette[Math.min(i + 1, palette.length - 1)]);
  return [
    Math.round(a[0] + (b[0] - a[0]) * f),
    Math.round(a[1] + (b[1] - a[1]) * f),
    Math.round(a[2] + (b[2] - a[2]) * f),
  ];
}

export function normalize(value, min, max, log = false) {
  if (log) {
    const lv = Math.log10(Math.max(1e-6, value - min + 1));
    const lmax = Math.log10(Math.max(1e-6, max - min + 1));
    return lmax === 0 ? 0 : lv / lmax;
  }
  if (max === min) return 0.5;
  return (value - min) / (max - min);
}
