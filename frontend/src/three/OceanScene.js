import { useMemo, useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { OrbitControls, Html, Stars } from "@react-three/drei";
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
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, s, s);
  _glow = new THREE.CanvasTexture(cv);
  return _glow;
}

/* ---------------- Ocean surface (animated shader) ---------------- */
const vertexShader = `
uniform float uTime;
varying vec2 vUv; varying float vElev;
void main(){
  vUv = uv; vec3 p = position;
  float e = sin(p.x*0.28 + uTime*0.6)*0.5 + sin(p.y*0.4 - uTime*0.8)*0.4 + sin((p.x+p.y)*0.16 + uTime*0.35)*0.28;
  p.z += e; vElev = e;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(p,1.0);
}`;
const fragmentShader = `
uniform sampler2D uRamp; uniform float uTime; uniform float uBias;
varying vec2 vUv; varying float vElev;
void main(){
  float band = sin(vUv.x*7.0 + uTime*0.25)*0.04;
  float t = clamp(uBias + (1.0-vUv.y)*0.26 + band + vElev*0.06, 0.0, 1.0);
  vec3 col = texture2D(uRamp, vec2(t,0.5)).rgb;
  float caustic = pow(max(0.0, sin(vUv.x*40.0+uTime)*sin(vUv.y*40.0-uTime*0.7)), 6.0)*0.15;
  float shine = smoothstep(0.3,0.55,vElev)*0.3;
  gl_FragColor = vec4(col + shine + caustic, 0.5);
}`;

function OceanSurface({ ramp, bias }) {
  const matRef = useRef();
  const uniforms = useMemo(() => ({ uTime: { value: 0 }, uRamp: { value: makeRampTexture(ramp) }, uBias: { value: bias } }), []);
  useMemo(() => { uniforms.uRamp.value = makeRampTexture(ramp); uniforms.uBias.value = bias; }, [ramp, bias]);
  useFrame((_, dt) => { if (matRef.current) matRef.current.uniforms.uTime.value += dt; });
  return (
    <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.2, 0]}>
      <planeGeometry args={[SX, SZ, 150, 90]} />
      <shaderMaterial ref={matRef} uniforms={uniforms} vertexShader={vertexShader} fragmentShader={fragmentShader} transparent side={THREE.DoubleSide} opacity={0.55} />
    </mesh>
  );
}

/* ---------------- Seabed terrain ---------------- */
function Seabed() {
  const geo = useMemo(() => {
    const g = new THREE.PlaneGeometry(SX + 20, SZ + 20, 90, 60);
    const pos = g.attributes.position;
    const colors = [];
    const c1 = new THREE.Color("#3a0d0a"); // deep trench
    const c2 = new THREE.Color("#7a2410"); // slope
    const c3 = new THREE.Color("#c0631f"); // ridge
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i), y = pos.getY(i);
      const h = Math.sin(x * 0.18) * Math.cos(y * 0.22) * 2.4
        + Math.sin(x * 0.05 + y * 0.07) * 3.2
        + Math.cos(x * 0.4) * 0.8;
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

/* ---------------- Volumetric isotherm layers ---------------- */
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

/* ---------------- Active depth cutting plane ---------------- */
function DepthPlane({ activeDepth }) {
  const ref = useRef();
  useFrame(() => {
    if (ref.current) ref.current.position.y += (depthToY(activeDepth) - ref.current.position.y) * 0.12;
  });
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

/* ---------------- Drifting particles ---------------- */
function Plankton() {
  const ref = useRef();
  const geo = useMemo(() => {
    const n = 500;
    const arr = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      arr[i * 3] = (Math.random() - 0.5) * SX;
      arr[i * 3 + 1] = -Math.random() * Math.abs(FLOOR);
      arr[i * 3 + 2] = (Math.random() - 0.5) * SZ;
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(arr, 3));
    return g;
  }, []);
  useFrame((s) => { if (ref.current) ref.current.rotation.y = s.clock.elapsedTime * 0.02; });
  return (
    <points ref={ref} geometry={geo}>
      <pointsMaterial size={0.12} color="#7dd3fc" transparent opacity={0.5} sizeAttenuation depthWrite={false} />
    </points>
  );
}

/* ---------------- ARGO orb ---------------- */
function ArgoOrb({ f, selected, onSelect }) {
  const ref = useRef();
  const [hover, setHover] = useState(false);
  const x = lonToX(f.lon), z = latToZ(f.lat);
  const [r, g, b] = sampleRamp(tempToNorm(f.sst), "turbo");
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
        <sprite scale={big ? 3 : 2}>
          <spriteMaterial map={glowTexture()} color={col} transparent opacity={big ? 0.95 : 0.7} blending={THREE.AdditiveBlending} depthWrite={false} fog={false} />
        </sprite>
        <mesh
          data-testid={`argo-orb-${f.id}`}
          onClick={(e) => { e.stopPropagation(); onSelect(f.id); }}
          onPointerOver={(e) => { e.stopPropagation(); setHover(true); document.body.style.cursor = "pointer"; }}
          onPointerOut={() => { setHover(false); document.body.style.cursor = "default"; }}
          scale={big ? 1.5 : 1}
        >
          <sphereGeometry args={[0.42, 24, 24]} />
          <meshStandardMaterial color={col} emissive={col} emissiveIntensity={big ? 2 : 1} roughness={0.25} />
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

export default function OceanScene({ floats, depths, activeDepth, ramp, bias, selectedId, onSelect }) {
  return (
    <Canvas camera={{ position: [0, 9, 50], fov: 50 }} dpr={[1, 1.7]} data-testid="explorer-3d-canvas" gl={{ antialias: true }}>
      <color attach="background" args={["#03060f"]} />
      <fog attach="fog" args={["#06152a", 62, 190]} />
      <ambientLight intensity={0.75} />
      <hemisphereLight args={["#0891b2", "#7a2410", 1.1]} />
      <pointLight position={[0, 26, 18]} intensity={260} color="#38f0ff" distance={240} />
      <pointLight position={[-26, FLOOR + 6, -14]} intensity={180} color="#ff7a2f" distance={140} />
      <pointLight position={[24, FLOOR + 6, 14]} intensity={150} color="#ffb347" distance={140} />
      <Stars radius={150} depth={70} count={1500} factor={3.5} fade speed={0.4} />
      <OceanSurface ramp={ramp} bias={bias} />
      <ThermVolume ramp={ramp} activeDepth={activeDepth} depths={depths} />
      <DepthPlane activeDepth={activeDepth} />
      <Seabed />
      <Plankton />
      {floats.map((f) => <ArgoOrb key={f.id} f={f} selected={selectedId === f.id} onSelect={onSelect} />)}
      <OrbitControls enablePan={false} minDistance={24} maxDistance={120} maxPolarAngle={Math.PI / 1.85} target={[0, -8, 0]} />
    </Canvas>
  );
}
