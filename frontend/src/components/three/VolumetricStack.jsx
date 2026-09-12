import { useMemo } from "react";
import * as THREE from "three";
import { PALETTES, sampleColor } from "@/lib/palette";
import { WORLD } from "@/components/three/OceanScene";
import { DEPTHS } from "@/state/store";

const SUB_STEPS = 3;

function buildTexture(data, nx, ny, palette, min, max, log) {
  const buf = new Uint8Array(nx * ny * 4);
  const range = max - min || 1;
  for (let j = 0; j < ny; j++) {
    for (let i = 0; i < nx; i++) {
      const v = data[j][i];
      let t = (v - min) / range;
      if (log) t = Math.log10(Math.max(1e-3, t * 9 + 1));
      const [r, g, b] = sampleColor(t, palette);
      const idx = (j * nx + i) * 4;
      buf[idx] = r;
      buf[idx + 1] = g;
      buf[idx + 2] = b;
      buf[idx + 3] = 255;
    }
  }
  const tex = new THREE.DataTexture(buf, nx, ny, THREE.RGBAFormat);
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearFilter;
  tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
  tex.needsUpdate = true;
  return tex;
}

/** Precomputed noise-displaced plane geometry — organic, not gridded. */
function makeDisplacedPlane(w, h, wSeg, hSeg, seed = 0, amp = 0.4) {
  const geo = new THREE.PlaneGeometry(w, h, wSeg, hSeg);
  const pos = geo.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i);
    const nx =
      Math.sin(x * 0.28 + seed * 3.1) * 0.6 +
      Math.cos(y * 0.35 + seed * 2.4) * 0.5 +
      Math.sin(x * 0.6 + y * 0.7 + seed) * 0.25;
    pos.setZ(i, nx * amp);
  }
  geo.computeVertexNormals();
  return geo;
}

/**
 * Volumetric stack: interpolated depth slices with soft NormalBlending +
 * per-slice organic noise displacement, so layers read as a continuous smoky
 * volume rather than perfectly parallel sheets.
 */
export default function VolumetricStack({ volume, state }) {
  const palette = PALETTES[state.paletteName] || PALETTES.thermal;

  const layers = useMemo(() => {
    const { slices, nx, ny } = volume;
    const out = [];
    for (let k = 0; k < slices.length - 1; k++) {
      const a = slices[k];
      const b = slices[k + 1];
      const steps = k >= slices.length - 3 ? 1 : SUB_STEPS;
      for (let s = 0; s < steps; s++) {
        const f = s / steps;
        const grid = new Array(ny);
        for (let j = 0; j < ny; j++) {
          grid[j] = new Array(nx);
          for (let i = 0; i < nx; i++) {
            grid[j][i] = a.data[j][i] * (1 - f) + b.data[j][i] * f;
          }
        }
        const depth = a.depth + f * (b.depth - a.depth);
        out.push({ depth, grid, nx, ny, keyId: `${k}-${s}`, seed: k * SUB_STEPS + s });
      }
    }
    const last = slices[slices.length - 1];
    out.push({ depth: last.depth, grid: last.data, nx, ny, keyId: "last", seed: 999 });
    return out;
  }, [volume]);

  const layerColors = useMemo(
    () =>
      layers.map((l) => {
        let sum = 0;
        let count = 0;
        for (let j = 0; j < l.ny; j++) {
          for (let i = 0; i < l.nx; i++) {
            if (!isNaN(l.grid[j][i])) {
              sum += l.grid[j][i];
              count++;
            }
          }
        }
        const avgTemp = count > 0 ? sum / count : state.colorMin;
        
        let t = (avgTemp - state.colorMin) / (state.colorMax - state.colorMin || 1);
        if (state.logScale) t = Math.log10(Math.max(1e-3, t * 9 + 1));
        const [r, g, b] = sampleColor(t, palette);
        
        return new THREE.Color(`rgb(${r},${g},${b})`);
      }),
    [layers, palette, state.colorMin, state.colorMax, state.logScale],
  );

  const width = WORLD.x1 - WORLD.x0;
  const height = Math.abs(WORLD.z1 - WORLD.z0);
  const vex = (state.verticalExaggeration / 1000) * 8;

  // Reusable displaced geometries (memoized per seed).
  const geometries = useMemo(
    () => layers.map((l) => makeDisplacedPlane(width, height, 40, 24, l.seed, 0.35)),
    [layers, width, height],
  );

  return (
    <group>
      {layers.map((l, idx) => {
        const closestDist = Math.abs(l.depth - state.depth);
        const focus = Math.exp(-(closestDist * closestDist) / 400);
        // Focused layer solid & readable, others translucent haze
        const base = 0.06 + state.opacity * 0.05;
        const alpha = Math.min(0.94, base + focus * (state.opacity * 0.75));
        const y = -l.depth * vex;
        return (
          <mesh
            key={l.keyId}
            geometry={geometries[idx]}
            position={[WORLD.x1 / 2, y, WORLD.z1 / 2]}
            rotation={[-Math.PI / 2, 0, 0]}
            renderOrder={1000 - Math.round(l.depth)}
          >
            <meshBasicMaterial
              color={layerColors[idx]}
              transparent
              opacity={0.85}
              depthWrite={false}
              blending={THREE.NormalBlending}
              side={THREE.DoubleSide}
              toneMapped={false}
            />
          </mesh>
        );
      })}

      <VerticalWall volume={volume} state={state} face="north" />
      <VerticalWall volume={volume} state={state} face="east" />
    </group>
  );
}

function buildWallTexture(volume, palette, min, max, log, face) {
  const { slices, nx, ny } = volume;
  const across = face === "north" ? nx : ny;
  const nDepth = slices.length;
  // Interpolate to 60 rows for smooth vertical gradient
  const outRows = 80;
  const buf = new Uint8Array(across * outRows * 4);
  const range = max - min || 1;
  for (let r = 0; r < outRows; r++) {
    const dF = (r / (outRows - 1)) * (nDepth - 1);
    const d0 = Math.floor(dF);
    const d1 = Math.min(nDepth - 1, d0 + 1);
    const f = dF - d0;
    for (let i = 0; i < across; i++) {
      let v0, v1;
      if (face === "north") {
        v0 = slices[d0].data[ny - 1][i];
        v1 = slices[d1].data[ny - 1][i];
      } else {
        v0 = slices[d0].data[i][nx - 1];
        v1 = slices[d1].data[i][nx - 1];
      }
      const v = v0 * (1 - f) + v1 * f;
      let t = (v - min) / range;
      if (log) t = Math.log10(Math.max(1e-3, t * 9 + 1));
      const [rr, gg, bb] = sampleColor(t, palette);
      const idx = (r * across + i) * 4;
      buf[idx] = rr;
      buf[idx + 1] = gg;
      buf[idx + 2] = bb;
      buf[idx + 3] = 220;
    }
  }
  const tex = new THREE.DataTexture(buf, across, outRows, THREE.RGBAFormat);
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearFilter;
  tex.needsUpdate = true;
  return tex;
}

function VerticalWall({ volume, state, face }) {
  const palette = PALETTES[state.paletteName] || PALETTES.thermal;
  const tex = useMemo(
    () => buildWallTexture(volume, palette, state.colorMin, state.colorMax, state.logScale, face),
    [volume, palette, state.colorMin, state.colorMax, state.logScale, face],
  );

  const width = WORLD.x1 - WORLD.x0;
  const depthSpan = 1000 * (state.verticalExaggeration / 1000) * 8;

  if (face === "north") {
    return (
      <mesh position={[WORLD.x1 / 2, -depthSpan / 2, WORLD.z1]}>
        <planeGeometry args={[width, depthSpan, 1, 1]} />
        <meshBasicMaterial map={tex} transparent opacity={0.2} depthWrite={false} toneMapped={false} side={THREE.DoubleSide} blending={THREE.AdditiveBlending} />
      </mesh>
    );
  }
  return (
    <mesh position={[WORLD.x1, -depthSpan / 2, WORLD.z1 / 2]} rotation={[0, -Math.PI / 2, 0]}>
      <planeGeometry args={[Math.abs(WORLD.z1), depthSpan, 1, 1]} />
      <meshBasicMaterial map={tex} transparent opacity={0.2} depthWrite={false} toneMapped={false} side={THREE.DoubleSide} blending={THREE.AdditiveBlending} />
    </mesh>
  );
}
