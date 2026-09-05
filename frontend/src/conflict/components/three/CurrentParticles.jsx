import { useMemo, useRef } from "react";
import * as THREE from "three";
import { useFrame } from "@react-three/fiber";
import { WORLD } from "@conflict/components/three/OceanScene";

export default function CurrentParticles({ currents, state }) {
  const ref = useRef();
  const { positions, velocities, count } = useMemo(() => {
    const { nx, ny, u, v } = currents;
    const N = 900;
    const positions = new Float32Array(N * 3);
    const velocities = new Float32Array(N * 2);
    for (let i = 0; i < N; i++) {
      const gx = Math.floor(Math.random() * nx);
      const gy = Math.floor(Math.random() * ny);
      const x = (gx / (nx - 1)) * (WORLD.x1 - WORLD.x0);
      const z = (gy / (ny - 1)) * WORLD.z1;
      positions[i * 3] = x;
      positions[i * 3 + 1] = -state.depth * (state.verticalExaggeration / 1000) * 8 + 0.1;
      positions[i * 3 + 2] = z;
      velocities[i * 2] = u[gy][gx] * 0.6;
      velocities[i * 2 + 1] = -v[gy][gx] * 0.6;
    }
    return { positions, velocities, count: N };
  }, [currents, state.depth, state.verticalExaggeration]);

  useFrame((_, dt) => {
    if (!ref.current) return;
    const attr = ref.current.geometry.attributes.position;
    for (let i = 0; i < count; i++) {
      attr.array[i * 3] += velocities[i * 2] * dt;
      attr.array[i * 3 + 2] += velocities[i * 2 + 1] * dt;
      // wrap
      if (attr.array[i * 3] > WORLD.x1) attr.array[i * 3] = 0;
      if (attr.array[i * 3] < 0) attr.array[i * 3] = WORLD.x1;
      if (attr.array[i * 3 + 2] < WORLD.z1) attr.array[i * 3 + 2] = 0;
      if (attr.array[i * 3 + 2] > 0) attr.array[i * 3 + 2] = WORLD.z1;
      // follow current slice
      attr.array[i * 3 + 1] =
        -state.depth * (state.verticalExaggeration / 1000) * 8 + 0.15;
    }
    attr.needsUpdate = true;
  });

  return (
    <points ref={ref}>
      <bufferGeometry>
        <bufferAttribute
          attach="attributes-position"
          count={count}
          array={positions}
          itemSize={3}
        />
      </bufferGeometry>
      <pointsMaterial
        color="#00f0ff"
        size={0.18}
        transparent
        opacity={0.85}
        sizeAttenuation
        depthWrite={false}
      />
    </points>
  );
}
