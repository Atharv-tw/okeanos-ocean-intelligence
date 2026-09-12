import { useMemo } from "react";
import * as THREE from "three";
import { WORLD } from "@/components/three/OceanScene";

/**
 * The depth of an isotherm, drawn as a surface.
 *
 * For each column, the depth where the profile crosses the target temperature,
 * found by linear interpolation between the two levels that bracket it. The
 * target follows the midpoint of the HUD's colour range.
 *
 * **A column that never crosses it has no isotherm to draw.** Land, and any
 * water colder than the target all the way up, are the common cases. Those
 * used to fall through with `crossDepth = 0` and be drawn at the sea surface,
 * so the sheet covered India and the gulfs at 0 m and read as an isotherm
 * outcropping there. They are now dropped from the index, which removes the
 * triangles rather than moving them.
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
    const found = new Uint8Array(nx * ny);
    for (let j = 0; j < ny; j++) {
      for (let i = 0; i < nx; i++) {
        let crossDepth = null;
        for (let s = 0; s < slices.length - 1; s++) {
          const a = slices[s].data[j][i];
          const b = slices[s + 1].data[j][i];
          // NaN fails this comparison, which is what keeps land out.
          if ((a - targetTemp) * (b - targetTemp) <= 0) {
            const t = (targetTemp - a) / (b - a || 1e-6);
            crossDepth = slices[s].depth + t * (slices[s + 1].depth - slices[s].depth);
            break;
          }
        }
        const idx = j * nx + i;
        found[idx] = crossDepth == null ? 0 : 1;
        pos.setZ(idx, -(crossDepth ?? 0) * (state.verticalExaggeration / 1000) * 8);
      }
    }

    // Keep only triangles whose three corners all have an isotherm.
    const index = geom.getIndex();
    if (index) {
      const kept = [];
      for (let t = 0; t < index.count; t += 3) {
        const a = index.getX(t);
        const b = index.getX(t + 1);
        const c = index.getX(t + 2);
        if (found[a] && found[b] && found[c]) kept.push(a, b, c);
      }
      geom.setIndex(kept);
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
