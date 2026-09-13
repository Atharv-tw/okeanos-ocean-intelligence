import { Suspense, useMemo, useRef, useEffect, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { OrbitControls, Stars } from "@react-three/drei";
import * as THREE from "three";
import { useStore, DEPTHS } from "@/state/store";
import { fetchVolume, fetchSurface, fetchCurrents } from "@/lib/api";
import VolumetricStack from "@/components/three/VolumetricStack";
import CurrentParticles from "@/components/three/CurrentParticles";
import IsoSurface from "@/components/three/IsoSurface";
import SurfaceWater from "@/components/three/SurfaceWater";
import StreamlineArrows from "@/components/three/StreamlineArrows";
import SkyDome from "@/components/three/SkyDome";
import CameraController from "@/components/three/CameraController";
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
  // Remove fog by setting density to 0 for a highly vivid look
  return (
    <>
      <fogExp2 attach="fog" args={[finalCol.getHex(), 0]} />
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


function DiveCameraRig({ controlsRef }) {
  const { state } = useStore();
  const targetDepthY = useRef(0);
  const currentDepthY = useRef(0);

  useEffect(() => {
    targetDepthY.current = -state.depth * (state.verticalExaggeration / 1000) * 8;
  }, [state.depth, state.verticalExaggeration]);

  useFrame(({ camera }) => {
    if (state.followingObs || !controlsRef.current) return;
    
    const diff = targetDepthY.current - currentDepthY.current;
    if (Math.abs(diff) > 0.001) {
      const step = diff * 0.1;
      currentDepthY.current += step;
      camera.position.y += step;
      controlsRef.current.target.y += step;
    }
    // Subtle drift removed to eliminate tug-of-war with OrbitControls damping.
  });
  return null;
}

function IntroAnimation({ controlsRef }) {
  const intro = useRef({ done: false, init: false, startPos: new THREE.Vector3(30, 30, 60), endPos: new THREE.Vector3(30, 10, 30) });

  useFrame((state) => {
    if (intro.current.done || !controlsRef.current) return;
    
    if (!intro.current.init) {
      controlsRef.current.enableDamping = false;
      controlsRef.current.enabled = false;
      intro.current.init = true;
    }

    const t = state.clock.getElapsedTime();
    const duration = 2.5; 
    
    if (t < duration) {
      const progress = 1 - Math.pow(1 - (t / duration), 3);
      state.camera.position.lerpVectors(intro.current.startPos, intro.current.endPos, progress);
      controlsRef.current.target.set(30, -4, -12.5);
      controlsRef.current.update();
    } else {
      state.camera.position.copy(intro.current.endPos);
      controlsRef.current.target.set(30, -4, -12.5);
      controlsRef.current.update();
      
      controlsRef.current.enableDamping = true;
      controlsRef.current.enabled = true;
      intro.current.done = true;
    }
  });
  return null;
}

function SelectedPointColumn({ selectedPoint, state }) {
  if (!selectedPoint) return null;
  const x = WORLD.lonToX(selectedPoint.lon);
  const z = WORLD.latToZ(selectedPoint.lat);
  
  const height = (1000 / 1000) * 8 * (state.verticalExaggeration || 1);
  const y = -height / 2;
  
  return (
    <group position={[x, y, z]}>
      {/* Pillar mesh removed per request, but keeping the light and ring */}
      {/* 
      <mesh position={[0, height/2 + 0.05, 0]} rotation={[-Math.PI/2, 0, 0]}>
        <ringGeometry args={[0.4, 0.7, 32]} />
        <meshBasicMaterial color="#a855f7" side={THREE.DoubleSide} transparent opacity={0.9} />
      </mesh>
      */}
      {/* Light to illuminate the surface */}
      <pointLight position={[0, height/2, 0]} color="#06b6d4" intensity={2} distance={10} />
    </group>
  );
}

export default function OceanScene({ meta, selectedPoint, onError }) {
  const { state, dispatch } = useStore();
  const [volume, setVolume] = useState(null);
  const [surface, setSurface] = useState(null);
  const [currents, setCurrents] = useState(null);
  const controlsRef = useRef();

  /**
   * Load one field, and drop it if it fails.
   *
   * Each of these used to end in `.catch(() => {})`. A failed request left the
   * previous day's array in state, so the ocean on screen belonged to one date
   * while the timeline, the HUD and the exported snapshot all named another -
   * and scrubbing over a gap in the archive looked like an ocean that simply
   * did not change. The `alive` flag is the second half: without it a slow
   * response for an earlier day can land after a later one and overwrite it,
   * which scrubbing makes likely rather than theoretical.
   */
  useEffect(() => {
    let alive = true;
    fetchVolume({ day: state.day, dataset: state.dataset })
      .then((value) => alive && setVolume(value))
      .catch((e) => {
        if (!alive) return;
        setVolume(null);
        if (onError) onError(`volume: ${e.message}`);
      });
    return () => {
      alive = false;
    };
  }, [state.day, state.dataset, onError]);

  /* Each standard level's basin mean, for the depth readout. Computed here
   * because this is where the volume lives; published once per loaded volume,
   * not per frame. `null` for a level with no ocean cells, and for no volume at
   * all, so the readout shows a dash rather than a stale day's temperature. */
  useEffect(() => {
    const means = volume
      ? volume.slices.map(({ data }) => {
          let sum = 0;
          let n = 0;
          for (const row of data) {
            for (const v of row) {
              if (Number.isFinite(v)) {
                sum += v;
                n += 1;
              }
            }
          }
          return n ? sum / n : null;
        })
      : null;
    dispatch({ type: "SET", payload: { layerMeans: means } });
  }, [volume, dispatch]);

  useEffect(() => {
    let alive = true;
    fetchSurface({ variable: state.surfaceVar, day: state.day })
      .then((value) => alive && setSurface(value))
      .catch((e) => {
        if (!alive) return;
        setSurface(null);
        if (onError) onError(`surface ${state.surfaceVar}: ${e.message}`);
      });
    return () => {
      alive = false;
    };
  }, [state.day, state.surfaceVar, onError]);

  useEffect(() => {
    let alive = true;
    // fetchCurrents resolves to null below the surface by design - it does not
    // fabricate subsurface currents - so a null here is an answer, not a failure.
    fetchCurrents({ day: state.day, depth: state.depth })
      .then((value) => alive && setCurrents(value))
      .catch(() => alive && setCurrents(null));
    return () => {
      alive = false;
    };
  }, [state.day, state.depth]);

  useEffect(() => {
    if (!state.playing) return;
    const id = setInterval(() => dispatch({ type: "STEP_DAY", delta: 1 }), 900);
    return () => clearInterval(id);
  }, [state.playing, dispatch]);

  // Wheel event listener for depth removed to avoid interfering with OrbitControls zoom/touch.

  return (
    <Canvas
      data-testid="ocean-canvas"
      dpr={[1, 1.9]}
      camera={{ position: [30, 30, 60], fov: 55, near: 0.1, far: 600 }}
      gl={{ antialias: true, alpha: false, preserveDrawingBuffer: true, toneMapping: THREE.ACESFilmicToneMapping }}
      onCreated={({ gl }) => {
        /* A lost context otherwise leaves a permanently black canvas with the
         * HUD still drawn over it, which looks like the data failed to load.
         * Preventing the default lets the browser hand the context back, and
         * r3f rebuilds its resources on the restore event. */
        const canvas = gl.domElement;
        canvas.addEventListener("webglcontextlost", (e) => {
          e.preventDefault();
          // eslint-disable-next-line no-console
          console.warn("[okeanos] WebGL context lost; waiting for restore");
        });
        canvas.addEventListener("webglcontextrestored", () => {
          // eslint-disable-next-line no-console
          console.warn("[okeanos] WebGL context restored");
        });
      }}
    >
      <DepthFog day={state.day} depth={state.depth} />
      <SkyDome day={state.day} />

      <TimeOfDayLights day={state.day} />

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
        <SelectedPointColumn selectedPoint={selectedPoint} state={state} />
      </Suspense>

      <IntroAnimation controlsRef={controlsRef} />
      <DiveCameraRig controlsRef={controlsRef} />
      <CameraController controlsRef={controlsRef} meta={{ ...meta, selectedPoint }} />
      <OrbitControls
        ref={controlsRef}
        enablePan enableZoom enableRotate
        enableDamping dampingFactor={0.05}
        maxPolarAngle={Math.PI * 0.94}
        minDistance={6}
        maxDistance={120}
        target={[30, -4, -12.5]}
      />
    </Canvas>
  );
}
