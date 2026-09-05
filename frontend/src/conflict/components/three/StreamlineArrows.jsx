import { useMemo, useRef, useEffect } from "react";
import * as THREE from "three";
import { useFrame } from "@react-three/fiber";
import { WORLD } from "@conflict/components/three/OceanScene";

const ARROW_COUNT_X = 22;
const ARROW_COUNT_Y = 12;

/**
 * Instanced flat-lying directional arrows placed on a grid at the current depth,
 * oriented by the (u, v) current vector.
 */
export default function StreamlineArrows({ currents, state }) {
  const ref = useRef();
  const dummy = useMemo(() => new THREE.Object3D(), []);
  const count = ARROW_COUNT_X * ARROW_COUNT_Y;
  const yAxis = useMemo(() => new THREE.Vector3(0, 1, 0), []);

  const samples = useMemo(() => {
    if (!currents) return [];
    const { u, v, nx, ny } = currents;
    const arr = [];
    for (let j = 0; j < ARROW_COUNT_Y; j++) {
      for (let i = 0; i < ARROW_COUNT_X; i++) {
        const gx = Math.round((i / (ARROW_COUNT_X - 1)) * (nx - 1));
        const gy = Math.round((j / (ARROW_COUNT_Y - 1)) * (ny - 1));
        const uu = u[gy][gx];
        const vv = v[gy][gx];
        const mag = Math.sqrt(uu * uu + vv * vv);
        arr.push({
          x: (i / (ARROW_COUNT_X - 1)) * (WORLD.x1 - WORLD.x0),
          z: (j / (ARROW_COUNT_Y - 1)) * WORLD.z1,
          dirX: mag > 1e-6 ? uu / mag : 1,
          dirZ: mag > 1e-6 ? -vv / mag : 0,
          mag,
        });
      }
    }
    return arr;
  }, [currents]);

  useEffect(() => {
    if (!ref.current) return;
    const y = -state.depth * (state.verticalExaggeration / 1000) * 8 + 0.15;
    const dir = new THREE.Vector3();
    const q = new THREE.Quaternion();
    for (let idx = 0; idx < samples.length; idx++) {
      const s = samples[idx];
      dummy.position.set(s.x, y, s.z);
      // Cone tip is at +Y — rotate to point along horizontal (dirX, 0, dirZ)
      dir.set(s.dirX, 0, s.dirZ).normalize();
      q.setFromUnitVectors(yAxis, dir);
      dummy.quaternion.copy(q);
      const scale = 0.35 + Math.min(1.2, s.mag * 2.5);
      dummy.scale.set(scale, scale, scale);
      dummy.updateMatrix();
      ref.current.setMatrixAt(idx, dummy.matrix);
    }
    ref.current.instanceMatrix.needsUpdate = true;
  }, [samples, state.depth, state.verticalExaggeration, dummy, yAxis]);

  useFrame(({ clock }) => {
    if (!ref.current) return;
    ref.current.material.emissiveIntensity = 1.1 + 0.4 * Math.sin(clock.elapsedTime * 2);
  });

  return (
    <instancedMesh ref={ref} args={[undefined, undefined, count]}>
      <coneGeometry args={[0.14, 0.7, 6, 1]} />
      <meshStandardMaterial
        color="#e8faff"
        emissive="#00f0ff"
        emissiveIntensity={1.2}
        transparent
        opacity={0.9}
        depthWrite={false}
      />
    </instancedMesh>
  );
}
