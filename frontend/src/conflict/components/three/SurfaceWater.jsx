import { useMemo, useRef } from "react";
import * as THREE from "three";
import { useFrame } from "@react-three/fiber";
import { PALETTES, sampleColor } from "@conflict/lib/palette";
import { WORLD } from "@conflict/components/three/OceanScene";
import { sunHeight } from "@conflict/lib/timeOfDay";

function buildTexture(data, nx, ny, palette, min, max) {
  const buf = new Uint8Array(nx * ny * 4);
  const range = max - min || 1;
  for (let j = 0; j < ny; j++) {
    for (let i = 0; i < nx; i++) {
      const v = data[j][i];
      const t = (v - min) / range;
      const [r, g, b] = sampleColor(t, palette);
      const idx = (j * nx + i) * 4;
      buf[idx] = r;
      buf[idx + 1] = g;
      buf[idx + 2] = b;
      buf[idx + 3] = 230;
    }
  }
  const tex = new THREE.DataTexture(buf, nx, ny, THREE.RGBAFormat);
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearFilter;
  tex.needsUpdate = true;
  return tex;
}

/**
 * Realistic ocean surface: noise-driven vertex displacement (2 sines + 1 noise),
 * physical material with clearcoat + subsurface tint, colored by SST/surface var,
 * lighting matches day/night sun position.
 */
export default function SurfaceWater({ surface, state, day }) {
  const ref = useRef();
  const palette = PALETTES[state.paletteName] || PALETTES.thermal;

  const tex = useMemo(() => {
    const range = surface.var === "sst"
      ? [state.colorMin, state.colorMax]
      : [surface.min, surface.max];
    return buildTexture(surface.data, surface.nx, surface.ny, palette, range[0], range[1]);
  }, [surface, palette, state.colorMin, state.colorMax]);

  const width = WORLD.x1 - WORLD.x0;
  const height = Math.abs(WORLD.z1 - WORLD.z0);

  useFrame((s) => {
    if (!ref.current) return;
    const t = s.clock.elapsedTime;
    const pos = ref.current.geometry.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i);
      const y = pos.getY(i);
      // Multi-octave wave: primary swell + chop + micro noise
      const swell = Math.sin(x * 0.22 + t * 0.4) * 0.35 + Math.cos(y * 0.3 + t * 0.35) * 0.25;
      const chop = Math.sin(x * 0.9 + y * 0.7 + t * 1.4) * 0.09;
      const micro = Math.sin(x * 3.1 + y * 2.7 + t * 3.0) * 0.03;
      pos.setZ(i, swell + chop + micro);
    }
    pos.needsUpdate = true;
    ref.current.geometry.computeVertexNormals();
  });

  const sun = sunHeight(day || 0);
  // At night the surface goes dark & reflective; day = bright.
  const emissiveIntensity = 0.15 + sun * 0.55;
  const opacity = 0.72 + sun * 0.2;

  return (
    <mesh
      ref={ref}
      rotation={[-Math.PI / 2, 0, 0]}
      position={[WORLD.x1 / 2, 0.9, WORLD.z1 / 2]}
      castShadow={false}
      receiveShadow
    >
      <planeGeometry args={[width, height, 140, 60]} />
      <meshPhysicalMaterial
        map={tex}
        transparent
        opacity={opacity}
        roughness={0.28}
        metalness={0.05}
        clearcoat={0.9}
        clearcoatRoughness={0.2}
        sheen={0.4}
        sheenColor="#7fc9ff"
        emissive="#003a58"
        emissiveIntensity={emissiveIntensity}
        side={THREE.DoubleSide}
      />
    </mesh>
  );
}
