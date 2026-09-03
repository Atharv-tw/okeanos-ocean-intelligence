import { useMemo } from "react";
import * as THREE from "three";
import { Text } from "@react-three/drei";
import { WORLD } from "@/components/three/OceanScene";
import { DEPTHS } from "@/state/store";
import { useStore } from "@/state/store";
import { useFrame } from "@react-three/fiber";
import { useRef } from "react";

/**
 * 3D depth ruler ΓÇö a translucent vertical bar with tick marks, floating on
 * the north-west corner of the science volume. The current-depth marker
 * slides down as the user dives, giving a spatial sense of "how deep".
 */
export default function DepthRuler() {
  const { state } = useStore();
  const markerRef = useRef();
  const vex = (state.verticalExaggeration / 1000) * 8;
  const totalDepth = 1000 * vex;

  const anchorX = -6; // sits west of the science volume, always visible from any angle
  const anchorZ = -14; // aligned with the middle of the domain in Z

  useFrame(() => {
    if (!markerRef.current) return;
    const d = state.depthSmooth ?? state.depth;
    markerRef.current.position.y = -d * vex;
  });

  const ticks = useMemo(() => DEPTHS.map((d) => ({ d, y: -d * vex })), [vex]);

  return (
    <group position={[anchorX, 0, anchorZ]}>
      {/* Vertical rail */}
      <mesh position={[0, -totalDepth / 2, 0]}>
        <cylinderGeometry args={[0.06, 0.06, totalDepth, 12]} />
        <meshBasicMaterial color="#00f0ff" transparent opacity={0.55} />
      </mesh>

      {/* Ticks + labels */}
      {ticks.map((t) => (
        <group key={t.d} position={[0, t.y, 0]}>
          <mesh position={[0.5, 0, 0]}>
            <boxGeometry args={[0.9, 0.06, 0.06]} />
            <meshBasicMaterial color="#7dd3fc" transparent opacity={0.75} />
          </mesh>
          <Text
            position={[1.7, 0, 0]}
            fontSize={0.55}
            color="#e0f2fe"
            anchorX="left"
            anchorY="middle"
            outlineWidth={0.03}
            outlineColor="#01050a"
            fontWeight={700}
          >
            {t.d}m
          </Text>
        </group>
      ))}

      {/* Current-depth marker */}
      <group ref={markerRef}>
        <mesh position={[0, 0, 0]}>
          <sphereGeometry args={[0.35, 20, 20]} />
          <meshStandardMaterial
            color="#ffffff"
            emissive="#00f0ff"
            emissiveIntensity={2}
            toneMapped={false}
          />
        </mesh>
        <mesh position={[0, 0, 0]}>
          <torusGeometry args={[0.55, 0.06, 12, 32]} />
          <meshBasicMaterial color="#00f0ff" transparent opacity={0.7} />
        </mesh>
      </group>
    </group>
  );
}
