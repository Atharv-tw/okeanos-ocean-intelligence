import { useMemo, useRef } from "react";
import * as THREE from "three";
import { useFrame } from "@react-three/fiber";
import { useStore } from "@/state/store";
import { WORLD } from "@/components/three/OceanScene";

/**
 * Glowing tube trail showing the full trajectory of the selected float.
 * Rendered when an observation is selected. Uses TubeGeometry along a
 * CatmullRomCurve3 built from the trajectory points.
 */
export default function ArgoTrail() {
  const { state } = useStore();
  const meshRef = useRef();
  const traj = state.followingTrajectory;

  const geo = useMemo(() => {
    if (!traj || traj.length < 2) return null;
    const pts = traj.map((p) =>
      new THREE.Vector3(WORLD.lonToX(p.lon), 0.55, WORLD.latToZ(p.lat)),
    );
    const curve = new THREE.CatmullRomCurve3(pts, false, "catmullrom", 0.5);
    return new THREE.TubeGeometry(curve, Math.min(120, pts.length * 3), 0.08, 8, false);
  }, [traj]);

  useFrame(({ clock }) => {
    if (!meshRef.current) return;
    meshRef.current.material.opacity = 0.7 + 0.3 * Math.sin(clock.elapsedTime * 2);
  });

  if (!geo) return null;

  return (
    <mesh ref={meshRef} geometry={geo}>
      <meshBasicMaterial color="#00f0ff" transparent opacity={0.75} depthWrite={false} />
    </mesh>
  );
}
