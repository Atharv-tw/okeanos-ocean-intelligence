import { useMemo } from "react";
import * as THREE from "three";
import { WORLD } from "@conflict/components/three/OceanScene";

/**
 * Simulated iso-surface: pick a target temperature, and render a translucent
 * blob at the depth where the average slice temp crosses it. Good-enough
 * illustrative alternative to real marching cubes on the client.
 */
export default function IsoSurface({ volume, state }) {
  const targetTemp = (state.colorMin + state.colorMax) / 2;
  const geo = useMemo(() => {
    const geom = new THREE.PlaneGeometry(
      WORLD.x1 - WORLD.x0,
      Math.abs(WORLD.z1 - WORLD.z0),
      volume.nx - 1,
      volume.ny - 1,
    );
    const pos = geom.attributes.position;
    const { nx, ny, slices } = volume;
    // For each xy, find the depth at which the temperature crosses targetTemp
    for (let j = 0; j < ny; j++) {
      for (let i = 0; i < nx; i++) {
        let crossDepth = 0;
        for (let s = 0; s < slices.length - 1; s++) {
          const a = slices[s].data[j][i];
          const b = slices[s + 1].data[j][i];
          if ((a - targetTemp) * (b - targetTemp) <= 0) {
            const t = (targetTemp - a) / (b - a || 1e-6);
            crossDepth = slices[s].depth + t * (slices[s + 1].depth - slices[s].depth);
            break;
          }
        }
        const y = -crossDepth * (state.verticalExaggeration / 1000) * 8;
        const idx = j * nx + i;
        pos.setZ(idx, y);
      }
    }
    geom.computeVertexNormals();
    return geom;
  }, [volume, targetTemp, state.verticalExaggeration]);

  return (
    <mesh
      geometry={geo}
      rotation={[-Math.PI / 2, 0, 0]}
      position={[WORLD.x1 / 2, 0, WORLD.z1 / 2]}
    >
      <meshStandardMaterial
        color="#00f0ff"
        transparent
        opacity={0.35}
        side={THREE.DoubleSide}
        wireframe={false}
        metalness={0.2}
        roughness={0.4}
        emissive="#00f0ff"
        emissiveIntensity={0.25}
      />
    </mesh>
  );
}
