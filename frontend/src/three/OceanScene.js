import { useMemo, useRef, useState, useEffect } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { OrbitControls, Html, Stars, Line } from "@react-three/drei";
import { EffectComposer, Bloom, Vignette, ChromaticAberration } from "@react-three/postprocessing";
import { BlendFunction } from "postprocessing";
import * as THREE from "three";
import { sampleRamp, tempToNorm } from "@/lib/colormap";

const LON0 = 45, LON1 = 105, LAT0 = 5, LAT1 = 30;
const SX = 64, SZ = 34;
const FLOOR = -24;
export function lonToX(lon) { return ((lon - LON0) / (LON1 - LON0) - 0.5) * SX; }
export function latToZ(lat) { return -((lat - LAT0) / (LAT1 - LAT0) - 0.5) * SZ; }
export function depthToY(d) { return -(d / 1000) * (Math.abs(FLOOR) - 1.5); }

function makeRampTexture(ramp) {
  const n = 64;
  const data = new Uint8Array(n * 4);
  for (let i = 0; i < n; i++) {
    const [r, g, b] = sampleRamp(i / (n - 1), ramp);
    data.set([r, g, b, 255], i * 4);
  }
  const tex = new THREE.DataTexture(data, n, 1, THREE.RGBAFormat);
  tex.needsUpdate = true;
  return tex;
}

let _glow;
function glowTexture() {
  if (_glow) return _glow;
  const s = 128;
  const cv = document.createElement("canvas");
  cv.width = cv.height = s;
  const ctx = cv.getContext("2d");
  const g = ctx.createRadialGradient(s / 2, s / 2, 0, s / 2, s / 2, s / 2);
  g.addColorStop(0, "rgba(255,255,255,1)");
  g.addColorStop(0.2, "rgba(255,255,255,0.75)");
  g.addColorStop(0.5, "rgba(255,255,255,0.22)");
  g.addColorStop(1, "rgba(255,255,255,0)");
  ctx.fillStyle = g; ctx.fillRect(0, 0, s, s);
  _glow = new THREE.CanvasTexture(cv);
  return _glow;
}

let _swirl;
function swirlTexture() {
  if (_swirl) return _swirl;
  const s = 256;
  const cv = document.createElement("canvas");
  cv.width = cv.height = s;
  const ctx = cv.getContext("2d");
  ctx.translate(s / 2, s / 2);
  for (let arm = 0; arm < 3; arm++) {
    ctx.save();
    ctx.rotate((arm / 3) * Math.PI * 2);
    for (let t = 0; t < 220; t++) {
      const a = t * 0.14;
      const r = t * 0.5;
      const x = Math.cos(a) * r, y = Math.sin(a) * r;
      const alpha = Math.max(0, 1 - r / (s / 2)) * 0.9;
      ctx.beginPath();
      ctx.arc(x, y, 3.2 * (1 - r / (s / 2)) + 0.4, 0, Math.PI * 2);
      ctx.fillStyle = `rgba(255,255,255,${alpha})`;
      ctx.fill();
    }
    ctx.restore();
  }
  const core = ctx.createRadialGradient(0, 0, 0, 0, 0, s / 2);
  core.addColorStop(0, "rgba(255,255,255,0.9)");
  core.addColorStop(0.3, "rgba(255,255,255,0.1)");
  core.addColorStop(1, "rgba(255,255,255,0)");
  ctx.globalCompositeOperation = "lighter";
  ctx.fillStyle = core;
  ctx.fillRect(-s / 2, -s / 2, s, s);
  _swirl = new THREE.CanvasTexture(cv);
  return _swirl;
}

/* ---------------- Ocean surface ---------------- */
const vertexShader = `
uniform float uTime; uniform float uPhase;
varying vec2 vUv; varying float vElev;
void main(){
  vUv = uv; vec3 p = position;
  float ph = uPhase;
  float e = sin(p.x*0.28 + uTime*0.6 + ph)*0.5 + sin(p.y*0.4 - uTime*0.8 + ph*1.3)*0.4 + sin((p.x+p.y)*0.16 + uTime*0.35)*0.28;
  p.z += e; vElev = e;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(p,1.0);
}`;
const fragmentShader = `
uniform sampler2D uRamp; uniform float uTime; uniform float uBias; uniform float uPhase; uniform float uFreq;
varying vec2 vUv; varying float vElev;
void main(){
  float swirl = sin(vUv.x*uFreq + uPhase)*cos(vUv.y*uFreq*0.8 - uPhase*0.7)*0.12;
  float band = sin(vUv.x*7.0 + uTime*0.25)*0.04;
  float t = clamp(uBias + (1.0-vUv.y)*0.26 + band + swirl + vElev*0.06, 0.0, 1.0);
  vec3 col = texture2D(uRamp, vec2(t,0.5)).rgb;
  float caustic = pow(max(0.0, sin(vUv.x*40.0+uTime)*sin(vUv.y*40.0-uTime*0.7)), 6.0)*0.15;
  float shine = smoothstep(0.3,0.55,vElev)*0.3;
  gl_FragColor = vec4(col + shine + caustic, 0.55);
}`;

function OceanSurface({ ramp, bias, phase, freq }) {
  const matRef = useRef();
  const uniforms = useMemo(() => ({
    uTime: { value: 0 }, uRamp: { value: makeRampTexture(ramp) }, uBias: { value: bias },
    uPhase: { value: phase }, uFreq: { value: freq },
  }), []);
  useMemo(() => { uniforms.uRamp.value = makeRampTexture(ramp); uniforms.uBias.value = bias; uniforms.uFreq.value = freq; }, [ramp, bias, freq]);
  useFrame((_, dt) => {
    if (matRef.current) {
      matRef.current.uniforms.uTime.value += dt;
      matRef.current.uniforms.uPhase.value += (phase - matRef.current.uniforms.uPhase.value) * 0.05;
    }
  });
  return (
    <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.2, 0]}>
      <planeGeometry args={[SX, SZ, 150, 90]} />
      <shaderMaterial ref={matRef} uniforms={uniforms} vertexShader={vertexShader} fragmentShader={fragmentShader} transparent side={THREE.DoubleSide} />
    </mesh>
  );
}

/* ---------------- Seabed ---------------- */
function Seabed() {
  const geo = useMemo(() => {
    const g = new THREE.PlaneGeometry(SX + 20, SZ + 20, 90, 60);
    const pos = g.attributes.position;
    const colors = [];
    const c1 = new THREE.Color("#3a0d0a"), c2 = new THREE.Color("#7a2410"), c3 = new THREE.Color("#c0631f");
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i), y = pos.getY(i);
      const h = Math.sin(x * 0.18) * Math.cos(y * 0.22) * 2.4 + Math.sin(x * 0.05 + y * 0.07) * 3.2 + Math.cos(x * 0.4) * 0.8;
      pos.setZ(i, h);
      const t = THREE.MathUtils.clamp((h + 5) / 10, 0, 1);
      const col = t < 0.5 ? c1.clone().lerp(c2, t * 2) : c2.clone().lerp(c3, (t - 0.5) * 2);
      colors.push(col.r, col.g, col.b);
    }
    g.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
    g.computeVertexNormals();
    return g;
  }, []);
  return (
    <mesh geometry={geo} rotation={[-Math.PI / 2, 0, 0]} position={[0, FLOOR, 0]}>
      <meshStandardMaterial vertexColors roughness={0.9} metalness={0.05} emissive="#3d1206" emissiveIntensity={0.4} />
    </mesh>
  );
}

/* ---------------- Isotherm volume ---------------- */
function ThermVolume({ ramp, activeDepth, depths }) {
  return depths.map((d) => {
    const y = depthToY(d);
    const t = 1 - d / 1000;
    const [r, g, b] = sampleRamp(t * 0.85, ramp);
    const near = 1 - Math.min(1, Math.abs(d - activeDepth) / 260);
    return (
      <mesh key={d} rotation={[-Math.PI / 2, 0, 0]} position={[0, y, 0]}>
        <planeGeometry args={[SX * 0.98, SZ * 0.98]} />
        <meshBasicMaterial color={`rgb(${r},${g},${b})`} transparent opacity={0.05 + near * 0.22} side={THREE.DoubleSide} depthWrite={false} blending={THREE.AdditiveBlending} />
      </mesh>
    );
  });
}

/* ---------------- Mesoscale eddies (warm=CW, cold=CCW) ---------------- */
function Eddy({ pos, size, color, speed, dir }) {
  const ref = useRef();
  useFrame((s) => {
    if (ref.current) {
      ref.current.rotation.z = s.clock.elapsedTime * speed * dir;
      const p = 0.55 + Math.sin(s.clock.elapsedTime * 0.8 + pos[0]) * 0.25;
      ref.current.material.opacity = p;
    }
  });
  return (
    <mesh ref={ref} position={pos} rotation={[-Math.PI / 2, 0, 0]}>
      <planeGeometry args={[size, size]} />
      <meshBasicMaterial map={swirlTexture()} color={color} transparent opacity={0.6} blending={THREE.AdditiveBlending} depthWrite={false} side={THREE.DoubleSide} fog={false} />
    </mesh>
  );
}
function Eddies() {
  // [x, y, z, size, core]  warm-core spins clockwise, cold-core anti-clockwise
  const specs = [
    [-18, -6, -8, 12, "warm"], [16, -10, 6, 15, "cold"], [-4, -14, 10, 10, "warm"],
    [22, -4, -10, 9, "cold"], [-24, -8, 8, 11, "cold"], [6, -18, -6, 13, "warm"],
  ];
  return specs.map((e, i) => {
    const warm = e[4] === "warm";
    return (
      <Eddy key={i} pos={[e[0], e[1], e[2]]} size={e[3]}
        color={warm ? "#ff8a3d" : "#3fd8ff"}
        speed={0.18 + (i % 3) * 0.06}
        dir={warm ? 1 : -1} />
    );
  });
}

/* ---------------- ARGO drift trajectory trails ---------------- */
function TrailLine({ f }) {
  const points = useMemo(() => {
    const bx = lonToX(f.lon), bz = latToZ(f.lat);
    const arr = [];
    for (let i = 0; i < 9; i++) {
      const a = i / 8;
      const hx = Math.sin(i * 1.3 + f.lon) * 3.2 * (1 - a);
      const hz = Math.cos(i * 1.7 + f.lat) * 3.2 * (1 - a);
      arr.push([bx + hx, 0.5 - i * 0.06, bz + hz]);
    }
    return arr;
  }, [f.id]);
  return <Line points={points} color="#5eead4" lineWidth={1.6} transparent opacity={0.55} dashed dashScale={2} />;
}
function Trails({ floats }) {
  return floats.map((f) => <TrailLine key={f.id} f={f} />);
}

/* ---------------- Active depth plane ---------------- */
function DepthPlane({ activeDepth }) {
  const ref = useRef();
  useFrame(() => { if (ref.current) ref.current.position.y += (depthToY(activeDepth) - ref.current.position.y) * 0.12; });
  return (
    <group ref={ref} position={[0, depthToY(activeDepth), 0]}>
      <mesh rotation={[-Math.PI / 2, 0, 0]}>
        <planeGeometry args={[SX * 0.99, SZ * 0.99]} />
        <meshBasicMaterial color="#00f2fe" transparent opacity={0.08} side={THREE.DoubleSide} depthWrite={false} />
      </mesh>
      <lineSegments rotation={[-Math.PI / 2, 0, 0]}>
        <edgesGeometry args={[new THREE.PlaneGeometry(SX * 0.99, SZ * 0.99)]} />
        <lineBasicMaterial color="#00f2fe" transparent opacity={0.6} />
      </lineSegments>
    </group>
  );
}

/* ---------------- Plankton ---------------- */
function Plankton() {
  const ref = useRef();
  const geo = useMemo(() => {
    const n = 500; const arr = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) { arr[i * 3] = (Math.random() - 0.5) * SX; arr[i * 3 + 1] = -Math.random() * Math.abs(FLOOR); arr[i * 3 + 2] = (Math.random() - 0.5) * SZ; }
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(arr, 3)); return g;
  }, []);
  useFrame((s) => { if (ref.current) ref.current.rotation.y = s.clock.elapsedTime * 0.02; });
  return (
    <points ref={ref} geometry={geo}>
      <pointsMaterial size={0.12} color="#7dd3fc" transparent opacity={0.5} sizeAttenuation depthWrite={false} />
    </points>
  );
}

/* ---------------- ARGO orb ---------------- */
function ArgoOrb({ f, ramp, selected, onSelect }) {
  const ref = useRef();
  const [hover, setHover] = useState(false);
  const x = lonToX(f.lon), z = latToZ(f.lat);
  const [r, g, b] = sampleRamp(tempToNorm(f.sst), ramp);
  const col = `rgb(${r},${g},${b})`;
  useFrame((s) => { if (ref.current) ref.current.position.y = 0.9 + Math.sin(s.clock.elapsedTime * 1.3 + f.lon) * 0.3; });
  const big = hover || selected;
  return (
    <group position={[x, 0, z]}>
      <mesh position={[0, -4, 0]}>
        <cylinderGeometry args={[0.02, 0.02, 8, 6]} />
        <meshBasicMaterial color="#38bdf8" transparent opacity={0.3} />
      </mesh>
      <group ref={ref}>
        <sprite scale={big ? 3.4 : 2.2}>
          <spriteMaterial map={glowTexture()} color={col} transparent opacity={big ? 0.95 : 0.75} blending={THREE.AdditiveBlending} depthWrite={false} fog={false} />
        </sprite>
        <mesh
          data-testid={`argo-orb-${f.id}`}
          onClick={(e) => { e.stopPropagation(); onSelect(f.id); }}
          onPointerOver={(e) => { e.stopPropagation(); setHover(true); document.body.style.cursor = "pointer"; }}
          onPointerOut={() => { setHover(false); document.body.style.cursor = "default"; }}
          scale={big ? 1.5 : 1}
        >
          <sphereGeometry args={[0.42, 24, 24]} />
          <meshStandardMaterial color={col} emissive={col} emissiveIntensity={big ? 2.4 : 1.2} roughness={0.25} />
        </mesh>
        {big && (
          <Html center distanceFactor={30} position={[0, 1.3, 0]}>
            <div className="hud-panel rounded-sm px-2 py-1 font-mono text-[9px] whitespace-nowrap pointer-events-none">
              <span className="text-cyan-300">{f.name}</span>
              <span className="text-slate-400"> · {f.lat.toFixed(1)}°N {f.lon.toFixed(1)}°E</span>
              <span className="block text-amber-300">click → depth cuboid</span>
            </div>
          </Html>
        )}
      </group>
    </group>
  );
}

function easeInOut(t) { return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2; }

function Rig({ diveSignal, depths, onDepthChange, controlsRef }) {
  const { camera } = useThree();
  const dive = useRef({ active: false, t: 0, lastIdx: -1 });
  useEffect(() => {
    if (diveSignal > 0) {
      dive.current = { active: true, t: 0, lastIdx: -1 };
      if (controlsRef.current) controlsRef.current.enabled = false;
    }
  }, [diveSignal, controlsRef]);
  useFrame((s, dt) => {
    if (dive.current.active) {
      dive.current.t += dt / 4.5;
      const raw = dive.current.t;
      // down then back up
      const p = raw <= 1 ? raw : Math.max(0, 2 - raw);
      const e = easeInOut(Math.min(1, raw <= 1 ? raw : 1));
      const y = THREE.MathUtils.lerp(11, -21, p);
      camera.position.set(camera.position.x * 0.96, y, THREE.MathUtils.lerp(52, 34, p));
      camera.lookAt(0, y - 5, 0);
      const idx = Math.round(easeInOut(Math.min(1, p)) * (depths.length - 1));
      if (idx !== dive.current.lastIdx) { dive.current.lastIdx = idx; onDepthChange(idx); }
      if (raw >= 2) {
        dive.current.active = false;
        if (controlsRef.current) controlsRef.current.enabled = true;
      }
      return;
    }
    // idle cinematic drift
    const t = s.clock.elapsedTime * 0.04;
    camera.position.x += (Math.sin(t) * 6 - camera.position.x) * 0.006;
  });
  return null;
}

export default function OceanScene({ floats, depths, activeDepth, ramp, bias, phase, freq, selectedId, onSelect, diveSignal = 0, onDepthChange = () => {}, showTrails = true, showEddies = true }) {
  const controlsRef = useRef();
  return (
    <Canvas camera={{ position: [0, 9, 50], fov: 50 }} dpr={[1, 1.7]} data-testid="explorer-3d-canvas" gl={{ antialias: true }}>
      <color attach="background" args={["#03060f"]} />
      <fog attach="fog" args={["#06152a", 62, 190]} />
      <ambientLight intensity={0.7} />
      <hemisphereLight args={["#0891b2", "#7a2410", 1.1]} />
      <pointLight position={[0, 26, 18]} intensity={260} color="#38f0ff" distance={240} />
      <pointLight position={[-26, FLOOR + 6, -14]} intensity={180} color="#ff7a2f" distance={140} />
      <pointLight position={[24, FLOOR + 6, 14]} intensity={150} color="#ffb347" distance={140} />
      <Stars radius={150} depth={70} count={1500} factor={3.5} fade speed={0.4} />
      <Rig diveSignal={diveSignal} depths={depths} onDepthChange={onDepthChange} controlsRef={controlsRef} />
      <OceanSurface ramp={ramp} bias={bias} phase={phase} freq={freq} />
      <ThermVolume ramp={ramp} activeDepth={activeDepth} depths={depths} />
      {showEddies && <Eddies />}
      {showTrails && <Trails floats={floats} />}
      <DepthPlane activeDepth={activeDepth} />
      <Seabed />
      <Plankton />
      {floats.map((f) => <ArgoOrb key={f.id} f={f} ramp={ramp} selected={selectedId === f.id} onSelect={onSelect} />)}
      <OrbitControls ref={controlsRef} enablePan={false} minDistance={24} maxDistance={120} maxPolarAngle={Math.PI / 1.85} target={[0, -8, 0]} />
      <EffectComposer>
        <Bloom intensity={1.15} luminanceThreshold={0.18} luminanceSmoothing={0.9} mipmapBlur radius={0.7} />
        <ChromaticAberration blendFunction={BlendFunction.NORMAL} offset={[0.0006, 0.0009]} />
        <Vignette eskil={false} offset={0.25} darkness={0.85} />
      </EffectComposer>
    </Canvas>
  );
}
