import { useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { OrbitControls, Html, Edges } from "@react-three/drei";
import { sampleRamp, tempToNorm } from "@/lib/colormap";

const WIDTH = 7, GAP = 0.92, TOP = 6.5;

function Slab({ layer, i, active, onSelect, ramp }) {
  const ref = useRef();
  const [hover, setHover] = useState(false);
  const y = TOP - i * GAP;
  const [r, g, b] = sampleRamp(tempToNorm(layer.ai), ramp);
  const col = `rgb(${r},${g},${b})`;
  useFrame((state) => {
    if (active && ref.current) {
      ref.current.scale.x = 1.12 + Math.sin(state.clock.elapsedTime * 3) * 0.02;
      ref.current.scale.z = 1.12 + Math.sin(state.clock.elapsedTime * 3) * 0.02;
    } else if (ref.current) {
      ref.current.scale.x = hover ? 1.06 : 1;
      ref.current.scale.z = hover ? 1.06 : 1;
    }
  });
  return (
    <group position={[0, y, 0]}>
      <mesh
        ref={ref}
        data-testid={`depth-layer-item-${layer.depth}m`}
        onClick={(e) => { e.stopPropagation(); onSelect(i); }}
        onPointerOver={(e) => { e.stopPropagation(); setHover(true); document.body.style.cursor = "pointer"; }}
        onPointerOut={() => { setHover(false); document.body.style.cursor = "default"; }}
      >
        <boxGeometry args={[WIDTH, GAP * 0.86, WIDTH]} />
        <meshStandardMaterial color={col} emissive={col} emissiveIntensity={active ? 0.9 : 0.15} transparent opacity={active ? 1 : 0.82} roughness={0.4} />
        <Edges color={active ? "#00f2fe" : "#1e293b"} scale={1.001} threshold={15} />
      </mesh>
      {/* depth label */}
      <Html position={[WIDTH / 2 + 0.6, 0, 0]} center distanceFactor={22}>
        <div className={`font-mono text-[10px] whitespace-nowrap pointer-events-none ${active ? "text-cyan-300 font-bold" : "text-slate-500"}`}>
          {layer.depth}m · {layer.ai.toFixed(1)}°C
        </div>
      </Html>
    </group>
  );
}

export default function DepthCuboid({ profile, activeIndex, onSelect, ramp }) {
  return (
    <Canvas camera={{ position: [18, 3, 20], fov: 42 }} dpr={[1, 1.75]} data-testid="depth-cuboid-canvas">
      <color attach="background" args={["#050a17"]} />
      <ambientLight intensity={0.6} />
      <pointLight position={[10, 12, 10]} intensity={120} color="#00f2fe" distance={80} />
      <pointLight position={[-8, -6, -8]} intensity={70} color="#f59e0b" distance={70} />
      {profile.map((layer, i) => (
        <Slab key={layer.depth} layer={layer} i={i} active={i === activeIndex} onSelect={onSelect} ramp={ramp} />
      ))}
      <OrbitControls 
        enablePan={false} 
        enableDamping={true} 
        dampingFactor={0.05} 
        rotateSpeed={0.7} 
        zoomSpeed={0.8}
        makeDefault
        minDistance={10} 
        maxDistance={30} 
        target={[0, 0, 0]} 
        autoRotate 
        autoRotateSpeed={0.4} 
      />
    </Canvas>
  );
}
