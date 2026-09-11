import { useStore } from "@/state/store";
import { Play, Pause, SkipBack, SkipForward } from "lucide-react";

export default function HUDTimeline({ meta }) {
  const { state, dispatch } = useStore();
  const steps = meta?.timesteps || [];
  const currentDate = steps[state.day] || "—";

  return (
    <div
      data-testid="hud-timeline"
      className="fixed bottom-6 left-1/2 -translate-x-1/2 z-50 pointer-events-auto flex items-center gap-4 rounded-xl border border-white/10 bg-slate-950/90 p-3 shadow-2xl backdrop-blur-xl"
    >
      <div className="flex gap-1 border-r border-white/10 pr-4">
        <button
          data-testid="btn-prev"
          onClick={() => dispatch({ type: "STEP_DAY", delta: -1 })}
          className="rounded p-2 text-slate-400 hover:bg-white/10 hover:text-white transition"
          aria-label="Previous day"
        >
          <SkipBack className="h-4 w-4" />
        </button>
        <button
          data-testid="btn-play"
          onClick={() => dispatch({ type: "SET", payload: { playing: !state.playing } })}
          className="rounded p-2 text-cyan-400 hover:bg-cyan-900/30 transition"
          aria-label={state.playing ? "Pause" : "Play"}
        >
          {state.playing ? <Pause className="h-5 w-5" /> : <Play className="h-5 w-5 fill-current" />}
        </button>
        <button
          data-testid="btn-next"
          onClick={() => dispatch({ type: "STEP_DAY", delta: 1 })}
          className="rounded p-2 text-slate-400 hover:bg-white/10 hover:text-white transition"
          aria-label="Next day"
        >
          <SkipForward className="h-4 w-4" />
        </button>
      </div>

      <div className="flex flex-col gap-2 w-64 pr-2">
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
