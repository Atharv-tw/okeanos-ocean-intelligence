import { useMemo, useRef } from "react";
import * as THREE from "three";
import { useFrame } from "@react-three/fiber";
import { WORLD } from "@/components/three/OceanScene";

/**
 * Floating particulate matter ΓÇö a cloud of tiny points drifting slowly. Gives
 * the "real underwater camera" feel: you're not in empty space, you're
 * suspended in water with organic matter floating past.
 */
export default function Particulate({ state }) {
  const ref = useRef();
  const N = 1400;
  const dataW = (WORLD.x1 - WORLD.x0) * 3;
  const dataH = Math.abs(WORLD.z1 - WORLD.z0) * 3;

  const { positions, drifts } = useMemo(() => {
    const positions = new Float32Array(N * 3);
    const drifts = new Float32Array(N * 3);
    for (let i = 0; i < N; i++) {
      positions[i * 3] = (Math.random() - 0.5) * dataW + WORLD.x1 / 2;
      positions[i * 3 + 1] = -Math.random() * 90;
      positions[i * 3 + 2] = (Math.random() - 0.5) * dataH + WORLD.z1 / 2;
      drifts[i * 3] = (Math.random() - 0.5) * 0.05;
      drifts[i * 3 + 1] = (Math.random() - 0.5) * 0.02;
      drifts[i * 3 + 2] = (Math.random() - 0.5) * 0.05;
    }
    return { positions, drifts };
  }, [dataW, dataH]);

  useFrame((_, dt) => {
    if (!ref.current) return;
    const attr = ref.current.geometry.attributes.position;
    for (let i = 0; i < N; i++) {
      attr.array[i * 3] += drifts[i * 3] * dt * 6;
      attr.array[i * 3 + 1] += drifts[i * 3 + 1] * dt * 6;
      attr.array[i * 3 + 2] += drifts[i * 3 + 2] * dt * 6;
      // wrap around
      if (attr.array[i * 3] > WORLD.x1 / 2 + dataW / 2) attr.array[i * 3] -= dataW;
      if (attr.array[i * 3] < WORLD.x1 / 2 - dataW / 2) attr.array[i * 3] += dataW;
      if (attr.array[i * 3 + 2] > WORLD.z1 / 2 + dataH / 2) attr.array[i * 3 + 2] -= dataH;
      if (attr.array[i * 3 + 2] < WORLD.z1 / 2 - dataH / 2) attr.array[i * 3 + 2] += dataH;
      if (attr.array[i * 3 + 1] > 2) attr.array[i * 3 + 1] = -90;
      if (attr.array[i * 3 + 1] < -95) attr.array[i * 3 + 1] = 2;
    }
    attr.needsUpdate = true;
  });

  return (
    <points ref={ref}>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" count={N} array={positions} itemSize={3} />
      </bufferGeometry>
      <pointsMaterial
        color="#cfeafe"
        size={0.12}
        transparent
        opacity={0.45}
        sizeAttenuation
        depthWrite={false}
      />
    </points>
  );
}
