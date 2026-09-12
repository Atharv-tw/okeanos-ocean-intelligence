import { useStore } from "@/state/store";

const DATASETS = [
  { id: "ai_reconstruction", label: "AI Reconstruction", accent: "#00f0ff" },
  { id: "glorys_reference", label: "GLORYS Reference", accent: "#ffb800" },
  { id: "satellite_input", label: "Satellite Input", accent: "#ff2e93" },
];


export default function HUDLeftPanel() {
  const { state, dispatch } = useStore();

  return (
    <div
      data-testid="hud-left"
      className="fixed max-md:left-0 left-6 max-md:top-auto top-36 max-md:bottom-24 bottom-28 max-md:w-full w-[280px] z-40 flex max-md:flex-row flex-col max-md:gap-4 gap-5 pointer-events-auto max-md:overflow-x-auto overflow-y-auto hidden-scrollbar max-md:px-4"
    >
      {/* Environment Status */}
      <div className="hud-panel max-md:p-4 p-5 relative overflow-hidden shrink-0 max-md:w-[280px]">
        <div className="absolute top-0 right-0 w-24 h-24 bg-cyan-500/10 rounded-full blur-2xl -mr-10 -mt-10 pointer-events-none" />
        <div className="flex items-center gap-2 mb-3">
          <div className="w-1 h-3 rounded-full bg-cyan-400"></div>
          <div className="label-caps text-cyan-300">Environment Status</div>
        </div>
        <div className="grid grid-cols-2 gap-4 mt-2">
          <div className="bg-white/[0.02] border border-white/5 rounded-lg p-3">
            <div className="text-[9px] uppercase tracking-widest text-slate-400 mb-1 font-bold">Active Depth</div>
            <div className="font-mono text-cyan-400 text-lg glow-cyan">{state.depth}<span className="text-[10px] text-cyan-500/50 ml-1">m</span></div>
          </div>
          <div className="bg-white/[0.02] border border-white/5 rounded-lg p-3">
            <div className="text-[9px] uppercase tracking-widest text-slate-400 mb-1 font-bold">Z-Scale</div>
            <div className="font-mono text-slate-200 text-lg">{state.verticalExaggeration}<span className="text-[10px] text-slate-500 ml-1">×</span></div>
          </div>
        </div>
      </div>



      {/* Rendering */}
      <div className="hud-panel max-md:p-4 p-5 shrink-0 max-md:w-[280px]">
        <div className="flex items-center gap-2 mb-4">
          <div className="w-1 h-3 rounded-full bg-cyan-400"></div>
          <div className="label-caps text-cyan-300">Rendering Controls</div>
        </div>
        
        <div className="space-y-5">
          <div className="group">
            <div className="flex justify-between items-center text-[10px] text-slate-400 mb-2 transition-colors group-hover:text-cyan-200">
              <span className="uppercase tracking-widest font-bold">Opacity</span>
              <span className="data-value px-2 py-0.5 rounded bg-white/5 border border-white/10">{(state.opacity * 100).toFixed(0)}%</span>
            </div>
            <input
              data-testid="slider-opacity"
              type="range"
              min="0.1" max="1" step="0.05"
              value={state.opacity}
              onChange={(e) => dispatch({ type: "SET", payload: { opacity: +e.target.value } })}
              className="ocean-range w-full"
            />
          </div>
          
          <div className="group">
            <div className="flex justify-between items-center text-[10px] text-slate-400 mb-2 transition-colors group-hover:text-cyan-200">
              <span className="uppercase tracking-widest font-bold">Vertical Exaggeration</span>
              <span className="data-value px-2 py-0.5 rounded bg-white/5 border border-white/10">{state.verticalExaggeration}×</span>
            </div>
            <input
              data-testid="slider-vex"
              type="range"
              min="1" max="20" step="1"
              value={state.verticalExaggeration}
              onChange={(e) => dispatch({ type: "SET", payload: { verticalExaggeration: +e.target.value } })}
              className="ocean-range w-full"
            />
          </div>
          
          <div>
            <div className="flex justify-between items-center text-[10px] text-slate-400 mb-2">
              <span className="uppercase tracking-widest font-bold text-cyan-300/70">Color Range (°C)</span>
            </div>
            <div className="grid grid-cols-2 gap-3 relative">
              <div className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 text-slate-500 font-mono text-[10px] z-10">–</div>
              <input
                data-testid="input-cmin"
                type="number" value={state.colorMin}
                onChange={(e) => dispatch({ type: "SET", payload: { colorMin: +e.target.value } })}
                className="hud-btn px-3 py-2 rounded-lg text-xs font-mono text-cyan-100 text-center focus:ring-1 focus:ring-cyan-400 outline-none w-full"
              />
              <input
                data-testid="input-cmax"
                type="number" value={state.colorMax}
                onChange={(e) => dispatch({ type: "SET", payload: { colorMax: +e.target.value } })}
                className="hud-btn px-3 py-2 rounded-lg text-xs font-mono text-cyan-100 text-center focus:ring-1 focus:ring-cyan-400 outline-none w-full"
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
