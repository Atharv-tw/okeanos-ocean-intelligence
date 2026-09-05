import { useMemo } from "react";
import * as THREE from "three";
import { PALETTES, sampleColor } from "@conflict/lib/palette";
import { WORLD } from "@conflict/components/three/OceanScene";

function buildTexture(data, nx, ny, palette, min, max, log) {
  const size = nx * ny;
  const buf = new Uint8Array(size * 4);
  const flat = data.flat();
  const range = max - min || 1;
  for (let idx = 0; idx < size; idx++) {
    const v = flat[idx];
    let t = (v - min) / range;
    if (log) t = Math.log10(Math.max(1e-3, t * 9 + 1));
    const [r, g, b] = sampleColor(t, palette);
    buf[idx * 4] = r;
    buf[idx * 4 + 1] = g;
    buf[idx * 4 + 2] = b;
    buf[idx * 4 + 3] = 255;
  }
  const tex = new THREE.DataTexture(buf, nx, ny, THREE.RGBAFormat);
  tex.needsUpdate = true;
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearFilter;
  tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
  return tex;
}

export default function DepthSlice({ slice, state, isActive, nx, ny }) {
  const palette = PALETTES[state.paletteName] || PALETTES.thermal;
  const tex = useMemo(
    () =>
      buildTexture(
        slice.data,
        nx,
        ny,
        palette,
        state.colorMin,
        state.colorMax,
        state.logScale,
      ),
    [slice, nx, ny, palette, state.colorMin, state.colorMax, state.logScale],
  );

  const y = -slice.depth * (state.verticalExaggeration / 1000) * 8;
  const width = WORLD.x1 - WORLD.x0;
  const height = Math.abs(WORLD.z1 - WORLD.z0);

  const opacity = isActive ? Math.min(1, state.opacity + 0.2) : state.opacity * 0.55;

  return (
    <mesh
      position={[WORLD.x1 / 2, y, WORLD.z1 / 2]}
      rotation={[-Math.PI / 2, 0, 0]}
    >
      <planeGeometry args={[width, height, 1, 1]} />
      <meshBasicMaterial
        map={tex}
        transparent
        opacity={opacity}
        depthWrite={false}
        side={THREE.DoubleSide}
      />
    </mesh>
  );
}
