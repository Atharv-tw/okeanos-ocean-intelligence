import { DEPTHS } from "@conflict/state/store";

/**
 * Given the timeline day index (0..29), derive a time-of-day like phase.
 * We cycle through 3 full day/night cycles across 30 days so users always
 * see a shift as they scrub. `phase` = 0.0 → dawn, 0.25 → noon, 0.5 → dusk, 0.75 → midnight.
 */
export function dayPhase(day) {
  return ((day % 10) / 10) % 1; // one full cycle every 10 days
}

/**
 * 0 = midnight, 1 = noon. Smoothly derived from phase.
 */
export function sunHeight(day) {
  const p = dayPhase(day); // 0..1 (dawn -> noon -> dusk -> midnight -> dawn)
  // sinusoidal: at p=0.25 (noon) -> 1, at p=0.75 (midnight) -> 0
  return 0.5 + 0.5 * Math.sin((p - 0.25) * Math.PI * 2);
}

export function sunPosition(day, radius = 120) {
  const p = dayPhase(day);
  const angle = p * Math.PI * 2 - Math.PI / 2; // 0 -> horizon east
  const y = Math.sin(angle) * radius;
  const x = Math.cos(angle) * radius;
  const z = 40;
  return [x, y, z];
}

// Region geographic centers → world coords (matches OceanScene mapping)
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
