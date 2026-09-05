import { useMemo } from "react";
import * as THREE from "three";
import { Html } from "@react-three/drei";
import { WORLD } from "@sanchi/components/three/OceanScene";
import { useStore } from "@sanchi/state/store";

const TYPE_COLORS = {
  argo: "#00f0ff",
  glider: "#ffb800",
  ctd: "#10b981",
  bgc: "#ff2e93",
};

export default function ObservationMarkers({ observations, state }) {
  const { dispatch } = useStore();
  const items = useMemo(() => observations || [], [observations]);

  return (
    <group>
      {items.map((o) => {
        const x = WORLD.lonToX(o.lon);
        const z = WORLD.latToZ(o.lat);
        const y = 0.4;
        const color = TYPE_COLORS[o.type] || "#ffffff";
        const isSelected = state.selectedObsId === o.id;
        return (
          <group key={o.id} position={[x, y, z]}>
            <mesh
              onClick={(e) => {
                e.stopPropagation();
                dispatch({ type: "SET", payload: { selectedObsId: o.id } });
              }}
            >
              <sphereGeometry args={[isSelected ? 0.35 : 0.22, 12, 12]} />
              <meshBasicMaterial color={color} />
            </mesh>
            {/* vertical light-pillar down to 1000m */}
            <mesh position={[0, -4, 0]}>
              <cylinderGeometry args={[0.02, 0.02, 8, 6]} />
              <meshBasicMaterial color={color} transparent opacity={0.25} />
            </mesh>
            {isSelected && (
              <Html center distanceFactor={12} zIndexRange={[10, 0]}>
                <div className="pointer-events-none whitespace-nowrap px-2 py-1 text-[10px] font-mono uppercase tracking-widest rounded-sm"
                     style={{ background: "rgba(2,17,36,0.9)", color, border: `1px solid ${color}` }}>
                  {o.label}
                </div>
              </Html>
            )}
          </group>
        );
      })}
    </group>
  );
}
