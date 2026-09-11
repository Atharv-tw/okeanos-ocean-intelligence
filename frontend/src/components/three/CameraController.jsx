import { useEffect, useRef } from "react";
import { useThree } from "@react-three/fiber";
import gsap from "gsap";
import * as THREE from "three";
import { useStore } from "@/state/store";
import { regionWorldCenter } from "@/lib/timeOfDay";
import { WORLD } from "@/components/three/OceanScene";

/**
 * GSAP-driven cinematic camera:
 *  - On region change, fly the camera + orbit target to that region.
 *  - When following an observation, glide with the trajectory each timeline tick.
 */
export default function CameraController({ controlsRef, meta }) {
  const { camera } = useThree();
  const { state } = useStore();
  const lastKey = useRef(-1);
  const lastSelectedPointKey = useRef(null);

  // Region fly-to
  useEffect(() => {
    if (!controlsRef.current || !meta) return;
    if (state.cinematicKey === lastKey.current) return;
    lastKey.current = state.cinematicKey;

    const region = meta.regions?.find((r) => r.id === state.selectedRegion);
    const target = regionWorldCenter(region);
    if (!target) return;

    const dist = 8 + target.span * 0.9;
    const camX = target.x + dist * 0.6;
    const camY = 8 + dist * 0.35;
    const camZ = target.z + dist * 0.7;

    const t1 = gsap.to(controlsRef.current.target, {
      x: target.x,
      y: -2,
      z: target.z,
      duration: 1.8,
      ease: "power3.inOut",
      onUpdate: () => controlsRef.current?.update(),
    });
    const t2 = gsap.to(camera.position, {
      x: camX,
      y: camY,
      z: camZ,
      duration: 1.8,
      ease: "power3.inOut",
      onUpdate: () => camera?.updateProjectionMatrix(),
    });
    return () => {
      t1.kill();
      t2.kill();
    };
  }, [state.cinematicKey, state.selectedRegion, meta, camera, controlsRef]);

  // Follow-obs: tween to trajectory point on day change
  useEffect(() => {
    if (!state.followingObs || !state.followingTrajectory || !controlsRef.current) return;
    const traj = state.followingTrajectory;
    const pt = traj[Math.min(state.day, traj.length - 1)];
    if (!pt) return;
    const x = WORLD.lonToX(pt.lon);
    const z = WORLD.latToZ(pt.lat);
    const t1 = gsap.to(controlsRef.current.target, {
      x,
      y: -state.depth * (state.verticalExaggeration / 1000) * 8,
      z,
      duration: 1.1,
      ease: "power2.inOut",
      onUpdate: () => controlsRef.current?.update(),
    });
    const t2 = gsap.to(camera.position, {
      x: x + 6,
      y: 4 - state.depth * (state.verticalExaggeration / 1000) * 8,
      z: z + 6,
      duration: 1.1,
      ease: "power2.inOut",
    });
    return () => {
      t1.kill();
      t2.kill();
    };
  }, [state.followingObs, state.followingTrajectory, state.day, state.depth, state.verticalExaggeration, camera, controlsRef]);

  // Selected Point from MapExplorer fly-to
  useEffect(() => {
    if (!meta || !meta.selectedPoint || !controlsRef.current) return;
    const pt = meta.selectedPoint;

    // Stop infinite loop: only run if it's a new point
    const ptKey = `${pt.lat},${pt.lon}`;
    if (lastSelectedPointKey.current === ptKey) return;
    lastSelectedPointKey.current = ptKey;

    const x = WORLD.lonToX(pt.lon);
    const z = WORLD.latToZ(pt.lat);
    
    // Calculate actual depth to fly to
    const targetY = -state.depth * (state.verticalExaggeration / 1000) * 8;
    
    // Animate to point
    const t1 = gsap.to(controlsRef.current.target, {
      x,
      y: targetY,
      z,
      duration: 2.0,
      ease: "power3.inOut",
      onUpdate: () => controlsRef.current?.update(),
    });
    
    // Zoom camera in closely
    const t2 = gsap.to(camera.position, {
      x: x + 4,
      y: targetY + 6,
      z: z + 4,
      duration: 2.0,
      ease: "power3.inOut",
    });

    return () => {
      t1.kill();
      t2.kill();
    };
  }, [meta, camera, controlsRef, state.depth, state.verticalExaggeration]);

  return null;
}
