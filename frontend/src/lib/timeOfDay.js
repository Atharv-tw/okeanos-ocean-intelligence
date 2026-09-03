import { DEPTHS } from "@/state/store";

export function dayPhase(day) {
  return ((day % 10) / 10) % 1;
}

/** Sun height driven by timeline. 0 = midnight, 1 = noon. */
export function autoSunHeight(day) {
  const p = dayPhase(day);
  return 0.5 + 0.5 * Math.sin((p - 0.25) * Math.PI * 2);
}

export function autoSunPosition(day, radius = 120) {
  const p = dayPhase(day);
  const angle = p * Math.PI * 2 - Math.PI / 2;
  const y = Math.sin(angle) * radius;
  const x = Math.cos(angle) * radius;
  return [x, y, 40];
}

/** Manual override values. */
const OVERRIDES = {
  dawn: { h: 0.25, angle: -Math.PI * 0.02 },
  day: { h: 0.95, angle: Math.PI * 0.4 },
  dusk: { h: 0.28, angle: Math.PI * 0.98 },
  night: { h: 0.02, angle: Math.PI * 1.5 },
};

export function effectiveSunHeight(day, timeMode) {
  if (timeMode && timeMode !== "auto" && OVERRIDES[timeMode]) {
    return OVERRIDES[timeMode].h;
  }
  return autoSunHeight(day);
}

export function effectiveSunPosition(day, timeMode, radius = 120) {
  if (timeMode && timeMode !== "auto" && OVERRIDES[timeMode]) {
    const a = OVERRIDES[timeMode].angle;
    return [Math.cos(a) * radius, Math.sin(a) * radius, 40];
  }
  return autoSunPosition(day, radius);
}

// legacy helpers kept for imports
export const sunHeight = effectiveSunHeight;
export const sunPosition = effectiveSunPosition;

export function regionWorldCenter(region) {
  if (!region) return null;
  const LON_MIN = 45, LON_MAX = 105, LAT_MIN = 5, LAT_MAX = 30;
  const [lonMin, lonMax] = region.lon;
  const [latMin, latMax] = region.lat;
  const lon = (lonMin + lonMax) / 2;
  const lat = (latMin + latMax) / 2;
  const x = ((lon - LON_MIN) / (LON_MAX - LON_MIN)) * 60;
  const z = -((lat - LAT_MIN) / (LAT_MAX - LAT_MIN)) * 25;
  const span = Math.max(lonMax - lonMin, (latMax - latMin) * 2.4);
  return { x, z, span };
}
