import { useStore } from "@conflict/state/store";

export default function DepthReadout() {
  const { state } = useStore();
  const zones = [
    { max: 5, label: "Surface", color: "#7dd3fc" },
    { max: 50, label: "Mixed Layer", color: "#38bdf8" },
    { max: 200, label: "Thermocline", color: "#ffb800" },
    { max: 500, label: "Mesopelagic", color: "#8b5cf6" },
    { max: 1200, label: "Deep Ocean", color: "#334155" },
  ];
  const zone = zones.find((z) => state.depth <= z.max) || zones[zones.length - 1];

  return (
    <div
      data-testid="depth-readout"
      className="fixed left-1/2 -translate-x-1/2 top-24 z-30 pointer-events-none hud-panel px-6 py-2.5"
    >
      <div className="flex items-center gap-6">
        <div>
          <div className="label-caps">Depth</div>
          <div className="font-display text-2xl font-black glow-cyan" style={{ color: "#00f0ff" }}>
            {state.depth} m
          </div>
        </div>
        <div className="w-px h-8 bg-white/10" />
        <div>
          <div className="label-caps">Zone</div>
          <div className="text-sm font-bold" style={{ color: zone.color }}>
            {zone.label}
          </div>
        </div>
        <div className="w-px h-8 bg-white/10" />
        <div>
          <div className="label-caps">Scroll to dive</div>
          <div className="font-mono text-[10px] text-slate-400">↕ or use depth rail</div>
        </div>
      </div>
    </div>
  );
}
