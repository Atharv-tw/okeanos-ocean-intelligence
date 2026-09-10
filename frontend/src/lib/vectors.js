/**
 * Direction arrows for the vector layers, as plain GeoJSON LineStrings.
 *
 * The arrowhead is part of the geometry — shaft, then back down one barb and up
 * the other — so a single `line` layer draws the whole arrow and no icon has to
 * be registered with the map style.
 *
 * On the projection: this is Mercator, which is conformal, so a ground
 * displacement (east u, north v) at latitude φ maps to screen (u/cos φ, v/cos φ).
 * Dividing the longitude component by cos φ therefore keeps the drawn direction
 * equal to the true direction. Skipping it tilts every arrow, by up to 13° at
 * the northern edge of this domain — enough to make the Somali Current look like
 * it flows the wrong way across the Arabian Sea.
 */

const DEG = Math.PI / 180;

export function arrowsGeoJSON({ u, v, nLat, nLon, domain, stride = 6, maxSpeed }) {
  if (!u || !v) return { type: "FeatureCollection", features: [] };

  const features = [];
  const spacing = stride * domain.resolution;
  const fullLength = spacing * 0.9;
  const ceiling = maxSpeed > 0 ? maxSpeed : 1;

  for (let i = Math.floor(stride / 2); i < nLat; i += stride) {
    for (let j = Math.floor(stride / 2); j < nLon; j += stride) {
      const idx = i * nLon + j;
      const ue = u[idx];
      const vn = v[idx];
      if (!Number.isFinite(ue) || !Number.isFinite(vn)) continue;

      const speed = Math.hypot(ue, vn);
      if (speed <= 0) continue;

      const lat = domain.lat_min + i * domain.resolution;
      const lon = domain.lon_min + j * domain.resolution;
      const cosLat = Math.max(0.2, Math.cos(lat * DEG));

      // Shortest arrows stay visible; the longest never overruns its neighbour.
      const length = fullLength * (0.35 + 0.65 * Math.min(1, speed / ceiling));
      const ex = (ue / speed) * length;
      const ny = (vn / speed) * length;

      const tail = [lon - (ex / cosLat) / 2, lat - ny / 2];
      const head = [lon + (ex / cosLat) / 2, lat + ny / 2];

      const barb = (angle) => {
        const a = Math.atan2(ny, ex) + angle;
        return [
          head[0] - (Math.cos(a) * length * 0.32) / cosLat,
          head[1] - Math.sin(a) * length * 0.32,
        ];
      };

      features.push({
        type: "Feature",
        geometry: {
          type: "LineString",
          coordinates: [tail, head, barb(-0.45), head, barb(0.45)],
        },
        properties: { speed },
      });
    }
  }

  return { type: "FeatureCollection", features };
}
