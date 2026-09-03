import { Suspense, useMemo, useRef, useEffect, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { OrbitControls, Stars } from "@react-three/drei";
import * as THREE from "three";
import { useStore, DEPTHS } from "@/state/store";
import { fetchVolume, fetchSurface, fetchCurrents, fetchObservations } from "@/lib/api";
import VolumetricStack from "@/components/three/VolumetricStack";
import CurrentParticles from "@/components/three/CurrentParticles";
import ObservationMarkers from "@/components/three/ObservationMarkers";
import IsoSurface from "@/components/three/IsoSurface";
import SurfaceWater from "@/components/three/SurfaceWater";
import StreamlineArrows from "@/components/three/StreamlineArrows";
import SkyDome from "@/components/three/SkyDome";
import CameraController from "@/components/three/CameraController";
import Caustics from "@/components/three/Caustics";
import DepthRuler from "@/components/three/DepthRuler";
import Particulate from "@/components/three/Particulate";
import { effectiveSunHeight, effectiveSunPosition } from "@/lib/timeOfDay";

const LON_MIN = 45, LON_MAX = 105;
const LAT_MIN = 5, LAT_MAX = 30;
export const WORLD = {
  x0: 0, x1: 60, z0: 0, z1: -25,
  lonToX: (lon) => ((lon - LON_MIN) / (LON_MAX - LON_MIN)) * 60,
  latToZ: (lat) => -((lat - LAT_MIN) / (LAT_MAX - LAT_MIN)) * 25,
};

/**
 * Depth-aware fog. As the user dives, the fog color shifts from the surface
 * blue toward pure abyssal blue-black ΓÇö like a real underwater camera losing
 * light with depth. Sky tint influences only the top-most 20 metres.
 */
function DepthFog({ day, depth, timeMode }) {
  const dive = Math.min(1, depth / 500);
  const sun = effectiveSunHeight(day, timeMode);
  // Surface blues (day / night) ΓÇö never pink/orange underwater
  const dayBlue = new THREE.Color("#3b7fb8");
  const nightBlue = new THREE.Color("#04122a");
  const surfCol = dayBlue.clone().lerp(nightBlue, 1 - Math.pow(sun, 0.6));
  const trench = new THREE.Color("#01050d");
  const finalCol = surfCol.lerp(trench, dive);
  const density = 0.012 + dive * 0.03;
  return (
    <>
      <fogExp2 attach="fog" args={[finalCol.getHex(), density]} />
      <color attach="background" args={[finalCol.getHex()]} />
    </>
  );
}

/**
 * Soft, omni-directional lighting ΓÇö hemisphere sky/ground + a very gentle
 * ambient. No harsh directional spot on the water. The sun disk in the sky
 * is decorative only; scene lighting is diffuse.
 */
function AmbientLights({ day, timeMode }) {
  const sun = effectiveSunHeight(day, timeMode);
  const skyColor = sun > 0.5 ? "#b7d8ff" : sun > 0.2 ? "#f3a06a" : "#2a3e5c";
  const groundColor = sun > 0.5 ? "#1c3550" : sun > 0.2 ? "#301a2d" : "#040914";
  return (
    <>
      <hemisphereLight args={[skyColor, groundColor, 0.6 + sun * 0.6]} />
      <ambientLight intensity={0.25 + sun * 0.25} color={sun > 0.4 ? "#a8c8ec" : "#3a4d6e"} />
    </>
  );
}

/** Interpolates state.depthSmooth toward state.depth so the depth glider feels silky. */
function DepthInterpolator() {
  const { state, dispatch } = useStore();
  useFrame((_, dt) => {
    const cur = state.depthSmooth ?? 0;
    const target = state.depth;
    if (Math.abs(cur - target) < 0.05) return;
    const speed = 4; // higher = faster
    const next = cur + (target - cur) * Math.min(1, dt * speed);
    dispatch({ type: "SET_DEPTH_SMOOTH", value: next });
  });
  return null;
}

function DiveCameraRig() {
  const { state } = useStore();
  useFrame(({ camera, clock }) => {
    if (state.followingObs) return;
    const targetY = -(state.depthSmooth ?? state.depth) * (state.verticalExaggeration / 1000) * 8 + 6;
    camera.position.y += (targetY - camera.position.y) * 0.06;
    // gentle underwater "camera float" ΓÇö mimics diver breathing / current sway
    const t = clock.elapsedTime;
    const bob = Math.sin(t * 0.6) * 0.08 + Math.sin(t * 1.3) * 0.03;
    camera.position.y += bob * 0.02;
    camera.rotation.z = Math.sin(t * 0.25) * 0.006;
  });
  return null;
}

export default function OceanScene({ meta }) {
  const { state, dispatch } = useStore();
  const [volume, setVolume] = useState(null);
  const [surface, setSurface] = useState(null);
  const [currents, setCurrents] = useState(null);
  const [observations, setObservations] = useState([]);
  const controlsRef = useRef();

  useEffect(() => {
    fetchVolume({ day: state.day, dataset: state.dataset }).then(setVolume).catch(() => {});
  }, [state.day, state.dataset]);
  useEffect(() => {
    fetchSurface({ variable: state.surfaceVar, day: state.day }).then(setSurface).catch(() => {});
  }, [state.day, state.surfaceVar]);
  useEffect(() => {
    fetchCurrents({ day: state.day, depth: state.depth }).then(setCurrents).catch(() => {});
  }, [state.day, state.depth]);
  useEffect(() => {
    fetchObservations({ day: state.day }).then((r) => setObservations(r.observations || []));
  }, [state.day]);

  useEffect(() => {
    if (!state.playing) return;
    const id = setInterval(() => dispatch({ type: "STEP_DAY", delta: 1 }), 900);
    return () => clearInterval(id);
  }, [state.playing, dispatch]);

  useEffect(() => {
    const onWheel = (e) => {
      const dir = e.deltaY > 0 ? 1 : -1;
      dispatch({ type: "SET_DEPTH_INDEX", value: state.depthIndex + dir });
    };
    window.addEventListener("wheel", onWheel, { passive: true });
    return () => window.removeEventListener("wheel", onWheel);
  }, [state.depthIndex, dispatch]);

  const sun = effectiveSunHeight(state.day, state.timeMode);

  return (
    <Canvas
      data-testid="ocean-canvas"
      dpr={[1, 1.9]}
      camera={{ position: [30, 10, 30], fov: 55, near: 0.1, far: 700 }}
      gl={{
        antialias: true,
        alpha: false,
        preserveDrawingBuffer: true,
        toneMapping: THREE.ACESFilmicToneMapping,
      }}
    >
      <DepthFog day={state.day} depth={state.depthSmooth ?? state.depth} timeMode={state.timeMode} />
      <SkyDome day={state.day} timeMode={state.timeMode} />

      <AmbientLights day={state.day} timeMode={state.timeMode} />

      {sun < 0.3 && (
        <Stars radius={220} depth={80} count={1600} factor={3} fade speed={0.4} />
      )}

      <Suspense fallback={null}>
        {state.showSurface && surface && (
          <SurfaceWater surface={surface} state={state} day={state.day} timeMode={state.timeMode} />
        )}
        {state.showSlices && volume && (
          <VolumetricStack volume={volume} state={state} />
        )}
        <Caustics state={state} />
        <Particulate state={state} />
        <DepthRuler />
        {state.showIsosurface && volume && (
          <IsoSurface volume={volume} state={state} />
        )}
        {state.showCurrents && currents && (
          <CurrentParticles currents={currents} state={state} />
        )}
        {state.showStreamlines && currents && (
          <StreamlineArrows currents={currents} state={state} />
        )}
        {state.showObservations && (
          <ObservationMarkers observations={observations} state={state} />
        )}
      </Suspense>

      <DepthInterpolator />
      <DiveCameraRig />
      <CameraController controlsRef={controlsRef} meta={meta} />
      <OrbitControls
        ref={controlsRef}
        enablePan enableZoom enableRotate
        maxPolarAngle={Math.PI * 0.94}
        minDistance={4}
        maxDistance={140}
        target={[30, -2, -12]}
      />
    </Canvas>
  );
}
