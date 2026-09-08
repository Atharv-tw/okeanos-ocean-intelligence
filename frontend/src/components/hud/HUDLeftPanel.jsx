import { useStore } from "@/state/store";

const SURFACE_VARS = [
  { id: "sst", label: "Sea Surface Temperature", unit: "°C" },
];

const DATASETS = [
  { id: "ai_reconstruction", label: "AI Reconstruction", accent: "#00f0ff" },
  { id: "glorys_reference", label: "GLORYS Reference", accent: "#ffb800" },
  { id: "satellite_input", label: "Satellite Input", accent: "#ff2e93" },
];

const PALETTES = ["thermal", "viridis", "cividis"];

function Toggle({ testid, label, value, onChange }) {
  return (
    <button
      data-testid={testid}
      onClick={() => onChange(!value)}
      className={`hud-btn w-full flex items-center justify-between px-3 py-2 rounded-md text-[11px] uppercase tracking-widest font-bold ${value ? "active" : ""}`}
    >
      <span>{label}</span>
      <span className="w-6 h-3 rounded-full border border-current relative">
        <span
          className="absolute top-0.5 w-2 h-2 rounded-full bg-current transition-all"
          style={{ left: value ? "12px" : "2px" }}
        />
      </span>
    </button>
  );
}

export default function HUDLeftPanel() {
  const { state, dispatch } = useStore();

  return (
    <div
      data-testid="hud-left"
      className="fixed left-5 top-24 bottom-28 w-[300px] z-40 flex flex-col gap-4 pointer-events-auto overflow-y-auto hidden-scrollbar"
    >
      {/* Environment Status (Added for polish) */}
      <div className="hud-panel p-3">
        <div className="label-caps mb-2 text-cyan-300/80">Environment Status</div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <div className="text-[10px] text-slate-400 mb-0.5">Active Depth</div>
            <div className="font-mono text-cyan-400 text-base">{state.depth}m</div>
          </div>
          <div>
            <div className="text-[10px] text-slate-400 mb-0.5">Z-Scale</div>
            <div className="font-mono text-slate-200 text-base">{state.verticalExaggeration}×</div>
          </div>
        </div>
      </div>

      {/* Surface variable */}
      <div className="hud-panel p-3">
        <div className="label-caps mb-3">Surface Variable</div>
        <div className="grid grid-cols-2 gap-1.5">
          {SURFACE_VARS.map((v) => (
            <button
              key={v.id}
              data-testid={`svar-${v.id}`}
              onClick={() => dispatch({ type: "SET", payload: { surfaceVar: v.id } })}
              className={`hud-btn px-2 py-2 rounded-md text-[9px] uppercase tracking-wider font-bold ${state.surfaceVar === v.id ? "active" : ""}`}
              title={v.label}
            >
              {v.id.toUpperCase()}
            </button>
          ))}
        </div>
        <div className="mt-2 text-[10px] font-mono text-slate-500">
          {SURFACE_VARS.find((v) => v.id === state.surfaceVar)?.label}
        </div>
      </div>


      {/* Rendering */}
      <div className="hud-panel p-3">
        <div className="label-caps mb-3">Rendering</div>
        <div className="space-y-3">
          <div>
            <div className="flex justify-between text-[10px] text-slate-400 mb-1.5">
              <span>Opacity</span>
              <span className="data-value">{(state.opacity * 100).toFixed(0)}%</span>
            </div>
            <input
              data-testid="slider-opacity"
              type="range"
              min="0.1" max="1" step="0.05"
              value={state.opacity}
              onChange={(e) => dispatch({ type: "SET", payload: { opacity: +e.target.value } })}
              className="ocean-range"
            />
          </div>
          <div>
            <div className="flex justify-between text-[10px] text-slate-400 mb-1.5">
              <span>Vertical Exaggeration</span>
              <span className="data-value">{state.verticalExaggeration}×</span>
            </div>
            <input
              data-testid="slider-vex"
              type="range"
              min="1" max="20" step="1"
              value={state.verticalExaggeration}
              onChange={(e) => dispatch({ type: "SET", payload: { verticalExaggeration: +e.target.value } })}
              className="ocean-range"
            />
          </div>
          <div>
            <div className="flex justify-between text-[10px] text-slate-400 mb-1.5">
              <span>Color Range (°C)</span>
              <span className="data-value">{state.colorMin} – {state.colorMax}</span>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <input
                data-testid="input-cmin"
                type="number" value={state.colorMin}
                onChange={(e) => dispatch({ type: "SET", payload: { colorMin: +e.target.value } })}
                className="hud-btn px-2 py-1 rounded text-xs font-mono text-white bg-transparent"
              />
              <input
                data-testid="input-cmax"
                type="number" value={state.colorMax}
                onChange={(e) => dispatch({ type: "SET", payload: { colorMax: +e.target.value } })}
                className="hud-btn px-2 py-1 rounded text-xs font-mono text-white bg-transparent"
              />
            </div>
          </div>
          <div>
            <div className="label-caps mb-2">Palette</div>
            <div className="flex gap-1.5">
              {PALETTES.map((p) => (
                <button
                  key={p}
                  data-testid={`palette-${p}`}
                  onClick={() => dispatch({ type: "SET", payload: { paletteName: p } })}
                  className={`hud-btn flex-1 px-2 py-1.5 rounded text-[10px] uppercase tracking-widest font-bold ${state.paletteName === p ? "active" : ""}`}
                >
                  {p}
                </button>
              ))}
            </div>
          </div>
          <Toggle testid="toggle-log" label="Log Scale" value={state.logScale}
            onChange={(v) => dispatch({ type: "SET", payload: { logScale: v } })} />
        </div>
      </div>
    </div>
  );
}
