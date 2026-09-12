import { useStore } from "@/state/store";
import { Play, Pause, SkipBack, SkipForward } from "lucide-react";

export default function HUDTimeline({ meta }) {
  const { state, dispatch } = useStore();
  const steps = meta?.timesteps || [];
  const currentDate = steps[state.day] || "—";

  return (
    <div
      data-testid="hud-timeline"
      className="fixed bottom-2 md:bottom-6 left-1/2 -translate-x-1/2 z-50 pointer-events-auto flex items-center gap-2 md:gap-5 hud-panel-floating px-3 md:px-6 py-2 md:py-2.5 w-[95vw] md:w-auto"
    >
      <div className="flex items-center gap-2 border-r border-white/10 pr-5">
        <button
          data-testid="btn-prev"
          onClick={() => dispatch({ type: "STEP_DAY", delta: -1 })}
          className="hud-btn p-2 rounded-full flex items-center justify-center"
          aria-label="Previous day"
        >
          <SkipBack className="h-4 w-4" />
        </button>
        <button
          data-testid="btn-play"
          onClick={() => dispatch({ type: "SET", payload: { playing: !state.playing } })}
          className={`hud-btn p-2.5 rounded-full flex items-center justify-center transition-all ${state.playing ? "active scale-110" : ""}`}
          aria-label={state.playing ? "Pause" : "Play"}
        >
          {state.playing ? <Pause className="h-5 w-5" /> : <Play className="h-5 w-5 fill-current ml-0.5" />}
        </button>
        <button
          data-testid="btn-next"
          onClick={() => dispatch({ type: "STEP_DAY", delta: 1 })}
          className="hud-btn p-2 rounded-full flex items-center justify-center"
          aria-label="Next day"
        >
          <SkipForward className="h-4 w-4" />
        </button>
      </div>

      <div className="flex flex-col gap-2 flex-1 md:w-64 md:flex-none pr-1 md:pr-2">
        <div className="flex justify-between items-center">
          <label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold">Timeline</label>
          <span className="text-xs font-mono text-cyan-300 font-bold">{currentDate}</span>
        </div>
        <input
          data-testid="timeline-slider"
          type="range"
          min="0"
          max={Math.max(0, steps.length - 1)}
          value={state.day}
          onChange={(e) => dispatch({ type: "SET", payload: { day: +e.target.value } })}
          className="ocean-range w-full"
        />
      </div>
    </div>
  );
}
