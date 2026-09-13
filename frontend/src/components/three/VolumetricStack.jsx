import { useMemo } from "react";
import { Edges, Html } from "@react-three/drei";
import * as THREE from "three";
import { PALETTES, sampleColor } from "@/lib/palette";
import { WORLD } from "@/components/three/OceanScene";
import { DEPTHS } from "@/state/store";

/* Sheets per gap between adjacent standard depths. Three gives the dense,
 * continuous-looking stack (39 sheets) that main ships; only the first of each
 * three sits on a real standard depth, and `levelIndex` marks which. */
const SUB_STEPS = 3;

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
        // Only `s === 0` sits on a real standard depth. The other two are
        // visual interpolants at 1.67 m, 3.33 m and so on, and matching the
        // active layer on `depth` rather than on this index would compare
        // floats that were never meant to be equal.
        out.push({
          depth, grid, nx, ny, keyId: `${k}-${s}`, seed: k * SUB_STEPS + s,
          levelIndex: s === 0 ? k : null,
        });
      }
    }
    const last = slices[slices.length - 1];
    out.push({
      depth: last.depth, grid: last.data, nx, ny, keyId: "last", seed: 999,
      levelIndex: slices.length - 1,
    });
    return out;
  }, [volume]);

  /* Each sheet's basin mean, which is both the number shown on its label and
   * the value its single flat colour is sampled at. They are computed together
   * so the label can never disagree with the colour it sits on. */
  const layerTemps = useMemo(
    () => layers.map((l) => {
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
      return count > 0 ? sum / count : null;
    }),
    [layers],
  );

  const layerColors = useMemo(
    () =>
      layerTemps.map((avgTemp) => {
        let t = ((avgTemp ?? state.colorMin) - state.colorMin)
          / (state.colorMax - state.colorMin || 1);
        if (state.logScale) t = Math.log10(Math.max(1e-3, t * 9 + 1));
        const [r, g, b] = sampleColor(t, palette);
        return new THREE.Color(`rgb(${r},${g},${b})`);
      }),
    [layerTemps, palette, state.colorMin, state.colorMax, state.logScale],
  );

  const width = WORLD.x1 - WORLD.x0;
  const height = Math.abs(WORLD.z1 - WORLD.z0);
  const vex = (state.verticalExaggeration / 1000) * 8;

  // Reusable displaced geometries (memoized per seed).
  const geometries = useMemo(
    () => layers.map((l) => makeDisplacedPlane(width, height, 40, 24, l.seed, 0.35)),
    [layers, width, height],
  );

  /* The sea surface mesh *is* the 0 m level, so the stack must not draw a
   * second sheet there - two surfaces for one depth, and they read as
   * different things because their shading differs. When the surface is
   * switched off the stack takes 0 m back. */
  const surfaceOwns0m = !!state.showSurface;
  // Above 5 m that means the 0 m sheet and its two interpolants at 1.67 and
  // 3.33 m: they sit between the wave surface and the first real level and
  // would show as a second, flat top.
  const drawn = surfaceOwns0m ? layers.filter((l) => l.depth >= DEPTHS[1]) : layers;

  const activeY = -(DEPTHS[state.depthIndex] ?? 0) * vex;

  /* Tall enough to read as a slab, never so tall that it engulfs the levels
   * either side - near the surface they are only 0.3 world units apart. */
  const cageHeight = useMemo(() => {
    const i = state.depthIndex;
    const above = i > 0 ? DEPTHS[i] - DEPTHS[i - 1] : DEPTHS[1] - DEPTHS[0];
    const below = i < DEPTHS.length - 1 ? DEPTHS[i + 1] - DEPTHS[i] : above;
    return Math.min(0.9, Math.max(0.16, 0.55 * Math.min(above, below) * vex));
  }, [state.depthIndex, vex]);

  // From `layers`, not `drawn`: at 0 m the sheet belongs to the sea surface,
  // but the level still has a temperature and still has to be labelled.
  const activeTemp = layerTemps[layers.findIndex((l) => l.levelIndex === state.depthIndex)];

  return (
    <group>
      {/* Every sheet at one fixed opacity, as on main. The selection is shown
          by the cage and chip below rather than by dimming the rest of the
          stack, which changed every sheet's colour and hid the deep ocean. */}
      {drawn.map((l) => {
        const idx = layers.indexOf(l);
        return (
          <mesh
            key={l.keyId}
            geometry={geometries[idx]}
            position={[WORLD.x1 / 2, -l.depth * vex, WORLD.z1 / 2]}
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

      {/* The selected-depth marker: a cage around the slice, not a border.
       *
       * A hairline rectangle drawn on a zero-thickness plane is invisible from
       * the angle this scene is actually viewed at - edge on, the plane is
       * already a one-pixel band and the outline just adds two more. A box
       * with real height reads as a slab being isolated from the stack, and
       * its twelve edges stay legible from any direction. */}
      <group position={[WORLD.x1 / 2, activeY, WORLD.z1 / 2]}>
        <mesh renderOrder={2002}>
          <boxGeometry args={[width * 1.015, cageHeight, height * 1.015]} />
          <meshBasicMaterial
            color="#00f0ff"
            transparent
            opacity={0.07}
            depthWrite={false}
            side={THREE.DoubleSide}
            toneMapped={false}
          />
          <Edges color="#00f0ff" threshold={15} />
        </mesh>

        {/* The selected level's mean temperature, on a solid chip. Bare text
            over pale sheets could not be read, and labelling every sheet
            stacked four lines on top of each other near the surface. */}
        {activeTemp != null && (
          <Html position={[0, cageHeight / 2 + 0.15, 0]} center distanceFactor={26} zIndexRange={[30, 0]} style={{ pointerEvents: "none" }}>
            <div className="flex items-center gap-2 whitespace-nowrap rounded-full border border-cyan-400/70 bg-[#02111f]/95 px-3 py-1.5 shadow-[0_0_20px_rgba(0,240,255,0.35)]">
              <span className="font-mono text-[13px] font-bold text-cyan-300">{DEPTHS[state.depthIndex]} m</span>
              <span className="h-3 w-px bg-cyan-400/40" />
              <span className="font-mono text-[15px] font-bold text-white">{activeTemp.toFixed(1)}°C</span>
              <span className="font-mono text-[9px] uppercase tracking-widest text-slate-300">mean</span>
            </div>
          </Html>
        )}
      </group>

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
