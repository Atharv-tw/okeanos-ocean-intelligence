import { useStore } from "@/state/store";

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
      className="fixed left-1/2 -translate-x-1/2 top-28 z-30 pointer-events-none hud-panel-floating px-8 py-3 flex items-center gap-8"
    >
      <div className="flex items-baseline gap-2">
        <div className="font-display text-4xl font-black glow-cyan tracking-tight" style={{ color: "#00f0ff" }}>
          {state.depth}
        </div>
        <div className="text-cyan-400/60 font-bold text-sm">m</div>
      </div>
      
      <div className="w-px h-10 bg-white/10" />
      
      <div className="flex flex-col justify-center">
        <div className="label-caps mb-0.5">Ocean Zone</div>
        <div className="text-sm font-bold tracking-wide" style={{ color: zone.color, textShadow: `0 0 10px ${zone.color}66` }}>
          {zone.label}
        </div>
      </div>
      
      <div className="w-px h-10 bg-white/10" />
      
      {/* The selected level's basin-mean temperature, published by OceanScene
          when a volume loads. 0 m shows a dash by design; a level with no data
          also shows a dash rather than a number from another day. */}
      <div data-testid="depth-temperature" className="flex flex-col justify-center items-center min-w-[88px]">
        <div className="label-caps mb-0.5">Temperature</div>
        <div className="font-mono text-sm font-bold text-white">
          {state.depthIndex === 0 || state.layerMeans?.[state.depthIndex] == null
            ? "—"
            : `${state.layerMeans[state.depthIndex].toFixed(1)} °C`}
        </div>
      </div>
    </div>
  );
}
