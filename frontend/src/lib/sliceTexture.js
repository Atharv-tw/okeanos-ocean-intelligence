import * as THREE from "three";
import { sampleColor } from "@/lib/palette";

/**
 * A per-cell heatmap for one depth level.
 *
 * The horizontal layers in the volumetric stack are flat colours - each one
 * painted with its own spatial mean - so the selected layer would otherwise be
 * a single shade telling the viewer nothing about where the ocean is warm. The
 * active layer gets this instead.
 *
 * `data` is the nested `[ny][nx]` form `lib/api.js` decodes, row 0 = south.
 * `DataTexture`'s origin is bottom-left, so that maps straight through without
 * a flip.
 *
 * **Land and below-seafloor cells are transparent, not coloured.** This lived
 * in `DepthSlice.jsx` writing `alpha = 255` unconditionally, which sends NaN
 * through `sampleColor` and paints land at the cold end of the ramp - an
 * ice-cold continent that looks like data. That component was never mounted,
 * so the bug never shipped; it would have shipped the moment this was reused.
 */
export function buildSliceTexture(data, nx, ny, palette, min, max, log) {
  const buf = new Uint8Array(nx * ny * 4);
  const range = max - min || 1;
  for (let j = 0; j < ny; j++) {
    const row = data[j];
    for (let i = 0; i < nx; i++) {
      const idx = (j * nx + i) * 4;
      const v = row[i];
      if (!Number.isFinite(v)) {
        buf[idx + 3] = 0;
        continue;
      }
      let t = (v - min) / range;
      if (log) t = Math.log10(Math.max(1e-3, t * 9 + 1));
      const [r, g, b] = sampleColor(t, palette);
      buf[idx] = r;
      buf[idx + 1] = g;
      buf[idx + 2] = b;
      buf[idx + 3] = 255;
    }
  }
  const tex = new THREE.DataTexture(buf, nx, ny, THREE.RGBAFormat);
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearFilter;
  tex.wrapS = THREE.ClampToEdgeWrapping;
  tex.wrapT = THREE.ClampToEdgeWrapping;
  tex.needsUpdate = true;
  return tex;
}
