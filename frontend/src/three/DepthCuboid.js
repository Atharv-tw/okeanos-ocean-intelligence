import { useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { OrbitControls, Html, Edges } from "@react-three/drei";
import { sampleColor, normalize, PALETTES } from "@/lib/palette";

const WIDTH = 7, GAP = 0.92, TOP = 6.5;

function Slab({ layer, i, active, onSelect, ramp, range }) {
  const ref = useRef();
  const labelRef = useRef();
  const [hover, setHover] = useState(false);
  const y = TOP - i * GAP;
  // Below the sea floor the model has no water to predict and the API returns
  // null. Render that as an inert slab rather than colouring it as if it were
  // a temperature - normalize(null) would land on the cold end of the ramp and
  // read as a real, very cold measurement.
  const noWater = layer.ai == null || !Number.isFinite(layer.ai);
  // Stretched to this column, not to a fixed 0-32 degC. On a fixed scale the
  // whole 300-1000 m range spans about 4.8 to 12 degC and collapses to one
  // flat blue, so eight of the fifteen slabs carried no information at all.
  // The legend prints the range, because two screenshots stretched to
  // different columns are not comparable and must not look as if they are.
  const t = noWater ? 0 : normalize(layer.ai, range[0], range[1]);
  const palette = PALETTES[ramp] || PALETTES.thermal;
  const [r, g, b] = sampleColor(t, palette);
  const col = noWater ? "#1b2536" : `rgb(${r},${g},${b})`;
  useFrame((state) => {
    if (active && ref.current) {
      ref.current.scale.x = 1.12 + Math.sin(state.clock.elapsedTime * 3) * 0.02;
      ref.current.scale.z = 1.12 + Math.sin(state.clock.elapsedTime * 3) * 0.02;
    } else if (ref.current) {
      ref.current.scale.x = hover ? 1.06 : 1;
      ref.current.scale.z = hover ? 1.06 : 1;
    }

    if (labelRef.current) {
      const isVisible = state.camera.position.x > 0;
      labelRef.current.style.opacity = isVisible ? "1" : "0";
    }
  });
  return (
    <group position={[0, y, 0]}>
      <mesh
        ref={ref}
        onClick={(e) => { e.stopPropagation(); onSelect(i); }}
        onPointerOver={(e) => { e.stopPropagation(); setHover(true); document.body.style.cursor = "pointer"; }}
        onPointerOut={() => { setHover(false); document.body.style.cursor = "default"; }}
      >
        <boxGeometry args={[WIDTH, GAP * 0.86, WIDTH]} />
        <meshStandardMaterial color={col} emissive={col} emissiveIntensity={noWater ? 0 : (active ? 0.9 : 0.15)} transparent opacity={noWater ? 0.25 : (active ? 1 : 0.82)} roughness={0.4} />
        <Edges color={active ? "#00f2fe" : "#1e293b"} scale={1.001} threshold={15} />
      </mesh>
      {/* depth label */}
      {/* drei's Html defaults to a zIndexRange topping out at 16777271, which
          beats every z- class in the app - the labels drew straight through the
          expanded graph modal. Capping the range below the HUD layers (panels
          z-40, header z-50, modal z-60) puts them back over the canvas only. */}
      <Html position={[WIDTH / 2 + 0.6, 0, 0]} center distanceFactor={22} zIndexRange={[30, 0]}>
        <div ref={labelRef} className={`transition-opacity duration-300 font-mono text-[10px] whitespace-nowrap pointer-events-none ${active ? "text-white font-bold drop-shadow-[0_1px_1px_rgba(0,0,0,1)]" : "text-slate-300 drop-shadow-[0_1px_1px_rgba(0,0,0,1)]"}`}>
          {layer.depth}m · {noWater ? "no water" : `${layer.ai.toFixed(1)}°C`}
        </div>
      </Html>
    </group>
  );
}

export default function DepthCuboid({ profile, activeIndex, onSelect, ramp, range = [0, 32] }) {
  return (
    <Canvas camera={{ position: [20, 6, 22], fov: 42 }} dpr={[1, 1.75]}>
      <color attach="background" args={["#050a17"]} />
      <ambientLight intensity={0.6} />
      <pointLight position={[10, 12, 10]} intensity={120} color="#00f2fe" distance={80} />
      <pointLight position={[-8, -6, -8]} intensity={70} color="#f59e0b" distance={70} />
      {profile.map((layer, i) => (
        <Slab key={layer.depth} layer={layer} i={i} active={i === activeIndex} onSelect={onSelect} ramp={ramp} range={range} />
      ))}
      <OrbitControls
        enablePan={false}
        enableDamping={true}
        dampingFactor={0.05}
        rotateSpeed={0.7}
        zoomSpeed={0.8}
        minDistance={10}
        maxDistance={45}
        target={[0, 0, 0]}
        autoRotate
        autoRotateSpeed={0.4}
      />
    </Canvas>
  );
}
