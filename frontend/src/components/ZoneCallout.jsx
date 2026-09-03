import { useEffect, useState } from "react";
import { useStore } from "@/state/store";

const ZONES = [
  { max: 5, label: "Sea Surface", desc: "Satellite footprint · winds · SST" },
  { max: 50, label: "Mixed Layer", desc: "Well-mixed by wind & convection" },
  { max: 200, label: "Thermocline", desc: "Sharp temperature drop with depth" },
  { max: 500, label: "Mesopelagic", desc: "Twilight zone · low light" },
  { max: 1200, label: "Deep Ocean", desc: "Cold, quiet, near-uniform" },
];

/**
 * Depth-zone callout — pops a floating badge whenever the smooth depth
 * crosses a zone boundary. Gives spatial context to the dive.
 */
export default function ZoneCallout() {
  const { state } = useStore();
  const [zone, setZone] = useState(null);
  const [visible, setVisible] = useState(false);
  const [lastZoneId, setLastZoneId] = useState(null);

  useEffect(() => {
    const d = state.depthSmooth ?? state.depth;
    const z = ZONES.find((x) => d <= x.max) || ZONES[ZONES.length - 1];
    if (z.label !== lastZoneId) {
      setLastZoneId(z.label);
      setZone(z);
      setVisible(true);
      const t = setTimeout(() => setVisible(false), 2400);
      return () => clearTimeout(t);
    }
  }, [state.depthSmooth, state.depth, lastZoneId]);

  if (!zone) return null;

  return (
    <div
      data-testid="zone-callout"
      className="fixed left-1/2 -translate-x-1/2 top-[220px] z-40 pointer-events-none transition-all duration-500"
      style={{
        opacity: visible ? 1 : 0,
        transform: `translate(-50%, ${visible ? 0 : -12}px)`,
      }}
    >
      <div className="hud-panel px-6 py-3 flex items-center gap-4">
        <div className="w-2 h-8 rounded-full bg-cyan-400 shadow-[0_0_18px_#00f0ff]" />
        <div>
          <div className="label-caps text-cyan-300/80">Now Entering</div>
          <div className="font-display text-xl font-black text-slate-100 leading-tight">
            {zone.label}
          </div>
          <div className="text-[10px] font-mono text-slate-400 mt-0.5">{zone.desc}</div>
        </div>
      </div>
    </div>
  );
}
