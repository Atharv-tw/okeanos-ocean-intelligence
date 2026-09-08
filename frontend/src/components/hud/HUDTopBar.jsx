import { useStore } from "@/state/store";
import { sunHeight, dayPhase } from "@/lib/timeOfDay";
import { snapshotScene } from "@/lib/snapshot";
import { toast } from "sonner";

const MODES = [
  { id: "explorer", label: "Explorer" },
  { id: "validation", label: "Model vs Obs" },
  { id: "ai_analysis", label: "AI Analysis" },
];

function timeLabel(day) {
  const p = dayPhase(day);
  if (p < 0.1 || p > 0.9) return "Dawn";
  if (p < 0.4) return "Day";
  if (p < 0.6) return "Dusk";
  return "Night";
}

export default function HUDTopBar({ meta, onViewChange }) {
  const { state, dispatch } = useStore();
  const region = meta?.regions?.find((r) => r.id === state.selectedRegion);
  const sun = sunHeight(state.day);
  const label = timeLabel(state.day);
  const date = meta?.timesteps?.[state.day] || "";

  const onSnapshot = async () => {
    const ok = await snapshotScene({
      regionName: region?.name,
      dateStr: date,
      depthM: state.depth,
      dataset: state.dataset.replace(/_/g, " "),
      mode: state.mode,
    });
    toast(ok ? "Snapshot saved" : "Snapshot failed", {
      description: ok ? "Check your downloads" : "Try again",
      style: { background: "#021124", color: "#f8fafc", border: "1px solid rgba(0,240,255,0.3)" },
    });
  };

  return (
    <div
      data-testid="hud-topbar"
      className="fixed top-0 left-0 right-0 p-5 flex justify-between items-start z-50 pointer-events-none"
    >
      <div className="pointer-events-auto flex items-center gap-4 hud-panel px-4 py-2.5">
        <div className="w-2 h-2 rounded-full bg-cyan-400 pulse-ring" />
        <div>
          <div className="label-caps text-cyan-300/90">INCOIS · NIO Explorer</div>
          <div className="font-mono text-[10px] text-slate-400 mt-0.5">
            {region ? `${region.name} · ${region.lat[0]}–${region.lat[1]}°N · ${region.lon[0]}–${region.lon[1]}°E` : ""}
          </div>
        </div>
      </div>

      <div className="pointer-events-auto hud-panel p-1 flex gap-1" data-testid="mode-switcher">
        {MODES.map((m) => (
          <button
            key={m.id}
            data-testid={`mode-${m.id}`}
            onClick={() => dispatch({ type: "SET", payload: { mode: m.id } })}
            className={`hud-btn px-4 py-2 rounded-md text-[11px] uppercase tracking-widest font-bold ${state.mode === m.id ? "active" : ""}`}
          >
            {m.label}
          </button>
        ))}
      </div>

      <div className="pointer-events-auto flex items-center gap-2">
        <button
          data-testid="btn-2d-map"
          onClick={() => onViewChange && onViewChange("map")}
          className="hud-btn px-3 py-2 rounded-md text-[10px] uppercase tracking-widest font-bold"
          title="Return to 2D map"
        >
          2D Map
        </button>

        {/* Time of day chip */}
        <div
          data-testid="time-of-day"
          className="hud-panel px-3 py-2 flex items-center gap-2"
          title={`Timeline day ${state.day + 1}/30`}
        >
          <div
            className="w-3.5 h-3.5 rounded-full"
            style={{
              background: sun > 0.5
                ? `radial-gradient(circle, #fff2c9 20%, #ffc860 60%, transparent 80%)`
                : sun > 0.2
                  ? `radial-gradient(circle, #ffb37a 30%, #ff5b3a 70%, transparent 90%)`
                  : `radial-gradient(circle, #e8ecf5 30%, #7f97b8 60%, transparent 85%)`,
              boxShadow: `0 0 12px ${sun > 0.5 ? "#ffd05b" : sun > 0.2 ? "#ff6a3a" : "#7f97b8"}`,
            }}
          />
          <div className="text-[10px] font-mono font-bold text-slate-200 uppercase">{label}</div>
        </div>

        <select
          data-testid="region-select"
          value={state.selectedRegion}
          onChange={(e) => dispatch({ type: "SET_REGION", regionId: e.target.value })}
          className="hud-panel bg-transparent text-slate-200 text-xs px-3 py-2 outline-none cursor-pointer"
          style={{ background: "rgba(2,17,36,0.62)" }}
        >
          {(meta?.regions || []).map((r) => (
            <option key={r.id} value={r.id} style={{ background: "#021124" }}>
              {r.name}
            </option>
          ))}
        </select>

        <button
          data-testid="btn-snapshot"
          onClick={onSnapshot}
          className="hud-btn px-3 py-2 rounded-md text-[10px] uppercase tracking-widest font-bold"
          title="Download PNG snapshot"
        >
          Snapshot
        </button>

        <button
          data-testid="toggle-simple-mode"
          onClick={() => dispatch({ type: "SET", payload: { simpleMode: !state.simpleMode } })}
          className={`hud-btn px-3 py-2 rounded-md text-[10px] uppercase tracking-widest font-bold ${state.simpleMode ? "active" : ""}`}
        >
          {state.simpleMode ? "Advanced" : "Simple"}
        </button>
      </div>
    </div>
  );
}
