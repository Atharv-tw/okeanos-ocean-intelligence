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
import ArgoTrail from "@/components/three/ArgoTrail";
import { sunHeight, sunPosition } from "@/lib/timeOfDay";

const LON_MIN = 45, LON_MAX = 105;
const LAT_MIN = 5, LAT_MAX = 30;
export const WORLD = {
  x0: 0, x1: 60, z0: 0, z1: -25,
  lonToX: (lon) => ((lon - LON_MIN) / (LON_MAX - LON_MIN)) * 60,
  latToZ: (lat) => -((lat - LAT_MIN) / (LAT_MAX - LAT_MIN)) * 25,
};

/** Depth-aware fog: near black in the trench, sky-blue near surface, dusk-tinted at dawn/dusk */
function DepthFog({ day, depth }) {
  const dive = Math.min(1, depth / 500);
  const sun = sunHeight(day);
  const dayCol = new THREE.Color("#6ab4e8");
  const dawnCol = new THREE.Color("#c04d1a");
  const nightCol = new THREE.Color("#020614");
  const trench = new THREE.Color("#02071a");
  const dayW = Math.max(0, (sun - 0.35) / 0.4);
  const dawnW = Math.max(0, (Math.min(sun, 0.35) - 0.05) / 0.3);
  const nightW = Math.max(0, 1 - dayW - dawnW);
  const surfCol = new THREE.Color().addColors(
    dayCol.clone().multiplyScalar(Math.min(1, Math.max(0, dayW))),
    dawnCol.clone().multiplyScalar(Math.min(1, Math.max(0, dawnW))),
  ).add(nightCol.clone().multiplyScalar(Math.min(1, Math.max(0, nightW))));
  const finalCol = surfCol.lerp(trench, dive);
  const density = 0.012 + dive * 0.05;
  return (
    <>
      <fogExp2 attach="fog" args={[finalCol.getHex(), density]} />
      <color attach="background" args={[finalCol.getHex()]} />
    </>
  );
}

/** Ambient + sun light that changes color/intensity with the timeline. */
function TimeOfDayLights({ day }) {
  const sun = sunHeight(day);
  const [sx, sy, sz] = sunPosition(day, 60);
  const dawn = Math.max(0, (0.4 - Math.abs(sun - 0.35)) / 0.4);
  const dayC = new THREE.Color("#fff5d6").multiplyScalar(0.9);
  const dawnC = new THREE.Color("#ff8a3d").multiplyScalar(0.8);
  const nightC = new THREE.Color("#8faed6").multiplyScalar(0.35);
  const sunColor = dayC
    .multiplyScalar(Math.max(0, sun - 0.25))
    .add(dawnC.multiplyScalar(dawn))
    .add(nightC.multiplyScalar(Math.max(0, 0.25 - sun)));
  return (
    <>
      <ambientLight intensity={0.25 + sun * 0.35} color={sun > 0.4 ? "#b7d8ff" : "#3a4d6e"} />
      <directionalLight
        position={[sx, Math.max(4, sy), sz]}
        intensity={0.4 + sun * 1.1}
        color={sunColor}
        castShadow={false}
      />
      <pointLight position={[10, -8, 10]} intensity={0.9} color="#00f0ff" distance={45} />
      <pointLight position={[45, -12, -10]} intensity={0.7} color="#ff2e93" distance={45} />
    </>
  );
}

/** Underwater god-rays: additive translucent cones from the sun through the surface. */
function GodRays({ day, visible }) {
  const ref = useRef();
  const sun = sunHeight(day);
  useFrame(({ clock }) => {
    if (!ref.current) return;
    ref.current.material.opacity = 0.14 * sun * (0.7 + 0.3 * Math.sin(clock.elapsedTime * 0.6));
    ref.current.rotation.z = Math.sin(clock.elapsedTime * 0.3) * 0.05;
  });
  if (!visible || sun < 0.15) return null;
  return (
    <mesh ref={ref} position={[30, -8, -12]}>
      <coneGeometry args={[18, 60, 24, 1, true]} />
      <meshBasicMaterial
        color="#e8f6ff"
        transparent
        opacity={0.1}
        blending={THREE.AdditiveBlending}
        depthWrite={false}
        side={THREE.DoubleSide}
      />
    </mesh>
  );
}

function DiveCameraRig() {
  const { state } = useStore();
  useFrame(({ camera }) => {
    if (state.followingObs) return; // camera driven by CameraController while following
    const targetY = -state.depth * (state.verticalExaggeration / 1000) * 8 + 6;
    camera.position.y += (targetY - camera.position.y) * 0.05;
    const t = performance.now() * 0.0002;
    // subtle drift only – don't override region fly-to positions
    camera.position.x += Math.sin(t) * 0.005;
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

  return (
    <Canvas
      data-testid="ocean-canvas"
      dpr={[1, 1.9]}
      camera={{ position: [30, 10, 30], fov: 55, near: 0.1, far: 600 }}
      gl={{ antialias: true, alpha: false, preserveDrawingBuffer: true, toneMapping: THREE.ACESFilmicToneMapping }}
    >
      <DepthFog day={state.day} depth={state.depth} />
      <SkyDome day={state.day} />

      <TimeOfDayLights day={state.day} />
      <GodRays day={state.day} visible={state.showGodRays} />

      {sunHeight(state.day) < 0.3 && (
        <Stars radius={200} depth={80} count={1400} factor={3} fade speed={0.5} />
      )}

      <Suspense fallback={null}>
        {state.showSurface && surface && (
          <SurfaceWater surface={surface} state={state} day={state.day} />
        )}
        {state.showSlices && volume && (
          <VolumetricStack volume={volume} state={state} />
        )}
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
          <>
            <ObservationMarkers observations={observations} state={state} />
            <ArgoTrail />
          </>
        )}
      </Suspense>

      <DiveCameraRig />
      <CameraController controlsRef={controlsRef} meta={meta} />
      <OrbitControls
        ref={controlsRef}
        enablePan enableZoom enableRotate
        maxPolarAngle={Math.PI * 0.94}
        minDistance={6}
        maxDistance={120}
        target={[30, -2, -12]}
      />
    </Canvas>
  );
}
