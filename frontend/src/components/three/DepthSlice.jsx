import { useMemo } from "react";
import * as THREE from "three";
import { PALETTES } from "@/lib/palette";
import { WORLD } from "@/components/three/OceanScene";
import { buildSliceTexture } from "@/lib/sliceTexture";

export default function DepthSlice({ slice, state, isActive, nx, ny }) {
  const palette = PALETTES[state.paletteName] || PALETTES.thermal;
  const tex = useMemo(
    () =>
      buildSliceTexture(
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
