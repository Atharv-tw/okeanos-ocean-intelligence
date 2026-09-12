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

  /**
   * One colour scale for every layer: the Color Range the HUD already shows.
   *
   * Each layer used to be stretched to its own min and max, so the warmest
   * water in a level always came out at the top of the palette - 29 °C at the
   * surface and 8 °C at 1000 m rendered as the same colour. In a stack whose
   * whole subject is how temperature falls with depth, that removed the signal
   * from the picture and left only the horizontal structure. It also made the
   * HUD's "Color Range (°C)" inputs inert: they were read only when a layer was
   * entirely NaN, so typing in them changed nothing.
   */
  const textures = useMemo(
    () =>
      layers.map((l) =>
        buildTexture(
          l.grid, l.nx, l.ny, palette,
          state.colorMin, Math.max(state.colorMax, state.colorMin + 0.1),
          state.logScale,
        ),
      ),
    [layers, palette, state.colorMin, state.colorMax, state.logScale],
  );

  const width = WORLD.x1 - WORLD.x0;
  const height = Math.abs(WORLD.z1 - WORLD.z0);
  const vex = (state.verticalExaggeration / 1000) * 8;

  const geometries = useMemo(
    () => layers.map((l) => makeDisplacedPlane(width, height, 40, 24, l.seed, 0.35)),
    [layers, width, height],
  );

  return (
    <group>
      {layers.map((l, idx) => {
        if (l.depth < 1) return null; // Hide 0m layer to avoid clipping the surface

        const closestDist = Math.abs(l.depth - state.depth);
        const focus = Math.exp(-(closestDist * closestDist) / 400);
        // Extremely low base opacity for the hologram look, increasing slightly near the focal depth
        const base = 0.05 + state.opacity * 0.05;
        const alpha = Math.min(0.4, base + focus * (state.opacity * 0.3));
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
              map={textures[idx]}
              transparent
              opacity={alpha}
              depthWrite={false}
              blending={THREE.AdditiveBlending} // This makes it glow like a hologram
              side={THREE.DoubleSide}
              toneMapped={false}
            />
          </mesh>
        );
      })}

      <VerticalWall state={state} face="north" />
      <VerticalWall state={state} face="south" />
      <VerticalWall state={state} face="east" />
      <VerticalWall state={state} face="west" />
    </group>
  );
}

// Glowing outer boundaries for the hologram tank
function VerticalWall({ state, face }) {
  const width = WORLD.x1 - WORLD.x0;
  const depthSpan = 1000 * (state.verticalExaggeration / 1000) * 8;

  const material = useMemo(() => {
    return new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending, // Glowing walls
      vertexShader: `
        varying vec2 vUv;
        void main() {
          vUv = uv;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        varying vec2 vUv;
        void main() {
          vec3 topCol = vec3(0.0, 0.4, 0.8); // Electric blue top
          vec3 botCol = vec3(0.0, 0.05, 0.2); // Darker blue bottom
          vec3 col = mix(botCol, topCol, vUv.y);
          // Very faint glowing edges
          float edgeX = smoothstep(0.0, 0.02, vUv.x) * smoothstep(1.0, 0.98, vUv.x);
          float edgeY = smoothstep(0.0, 0.02, vUv.y) * smoothstep(1.0, 0.98, vUv.y);
          float edge = 1.0 - (edgeX * edgeY);
          
          gl_FragColor = vec4(col + edge * 0.1, 0.15); // Glassy 0.15 opacity
        }
      `
    });
  }, []);

  if (face === "north") {
    return (
      <mesh position={[WORLD.x1 / 2, -depthSpan / 2, WORLD.z1]}>
        <planeGeometry args={[width, depthSpan, 1, 1]} />
        <primitive object={material} attach="material" />
      </mesh>
    );
  }
  if (face === "south") {
    return (
      <mesh position={[WORLD.x1 / 2, -depthSpan / 2, WORLD.z0]} rotation={[0, Math.PI, 0]}>
        <planeGeometry args={[width, depthSpan, 1, 1]} />
        <primitive object={material} attach="material" />
      </mesh>
    );
  }
  if (face === "west") {
    return (
      <mesh position={[WORLD.x0, -depthSpan / 2, WORLD.z1 / 2]} rotation={[0, Math.PI / 2, 0]}>
        <planeGeometry args={[Math.abs(WORLD.z1), depthSpan, 1, 1]} />
        <primitive object={material} attach="material" />
      </mesh>
    );
  }
  return (
    <mesh position={[WORLD.x1, -depthSpan / 2, WORLD.z1 / 2]} rotation={[0, -Math.PI / 2, 0]}>
      <planeGeometry args={[Math.abs(WORLD.z1), depthSpan, 1, 1]} />
      <primitive object={material} attach="material" />
    </mesh>
  );
}
