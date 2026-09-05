import { DEPTHS } from "@/state/store";

/**
 * Given the timeline day index (0..29), derive a time-of-day like phase.
 * We cycle through 3 full day/night cycles across 30 days so users always
 * see a shift as they scrub. `phase` = 0.0 → dawn, 0.25 → noon, 0.5 → dusk, 0.75 → midnight.
 */
export function dayPhase(day) {
  // Force phase to 0.25 so timeLabel returns "Day"
  return 0.25;
}

/**
 * 0 = midnight, 1 = noon. Smoothly derived from phase.
 */
export function sunHeight(day) {
  // Force sunHeight to 1.0, which maximizes daytime colors in SkyDome shader
  return 1.0;
}

export function sunPosition(day, radius = 120) {
  // Force sun position high in the sky for noon
  return [0, radius, 40];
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
