import { useEffect, useRef } from "react";
import { useThree } from "@react-three/fiber";
import gsap from "gsap";
import * as THREE from "three";
import { useStore } from "@conflict/state/store";
import { regionWorldCenter } from "@conflict/lib/timeOfDay";
import { WORLD } from "@conflict/components/three/OceanScene";

/**
 * GSAP-driven cinematic camera:
 *  - On region change, fly the camera + orbit target to that region.
 *  - When following an observation, glide with the trajectory each timeline tick.
 */
export default function CameraController({ controlsRef, meta }) {
  const { camera } = useThree();
  const { state } = useStore();
  const lastKey = useRef(-1);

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

    gsap.to(controlsRef.current.target, {
      x: target.x,
      y: -2,
      z: target.z,
      duration: 1.8,
      ease: "power3.inOut",
      onUpdate: () => controlsRef.current.update(),
    });
    gsap.to(camera.position, {
      x: camX,
      y: camY,
      z: camZ,
      duration: 1.8,
      ease: "power3.inOut",
      onUpdate: () => camera.updateProjectionMatrix(),
    });
  }, [state.cinematicKey, state.selectedRegion, meta, camera, controlsRef]);

  // Follow-obs: tween to trajectory point on day change
  useEffect(() => {
    if (!state.followingObs || !state.followingTrajectory || !controlsRef.current) return;
    const traj = state.followingTrajectory;
    const pt = traj[Math.min(state.day, traj.length - 1)];
    if (!pt) return;
    const x = WORLD.lonToX(pt.lon);
    const z = WORLD.latToZ(pt.lat);
    gsap.to(controlsRef.current.target, {
      x,
      y: -state.depth * (state.verticalExaggeration / 1000) * 8,
      z,
      duration: 1.1,
      ease: "power2.inOut",
      onUpdate: () => controlsRef.current.update(),
    });
    gsap.to(camera.position, {
      x: x + 6,
      y: 4 - state.depth * (state.verticalExaggeration / 1000) * 8,
      z: z + 6,
      duration: 1.1,
      ease: "power2.inOut",
    });
  }, [state.followingObs, state.followingTrajectory, state.day, state.depth, state.verticalExaggeration, camera, controlsRef]);

  return null;
}
